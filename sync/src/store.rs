//! What is kept: for each account a counter, and every version of every item of the last 30 days. Items are sealed before
//! they get here. This side never learns what is in them, and has no command that touches more than one of them at once,
//! except for deleting the whole account.
use rusqlite::{Connection, OptionalExtension, params};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

/// Replaced versions stay this long, so that a mistake on one device can be taken back on all.
pub const KEPT: i64 = 30 * 86400;
pub const ITEM: usize = 256 * 1024;
pub const ITEMS: i64 = 50_000;
pub const ROOM: i64 = 64 * 1024 * 1024;
/// One answer carries about this much at most.
const ANSWER: usize = 2 * 1024 * 1024;

#[derive(Serialize, Deserialize, Debug, PartialEq, Clone)]
pub struct Item {
    pub id: String,
    pub seq: i64,
    pub data: String,
}

#[derive(Deserialize, Clone)]
pub struct Change {
    pub id: String,
    /// The version this one is based on, 0 for a new item.
    #[serde(default)]
    pub base: i64,
    pub data: String,
}

#[derive(Serialize, Debug, PartialEq)]
pub struct Answer {
    pub seq: i64,
    pub more: bool,
    pub items: Vec<Item>,
}

#[derive(Serialize, Debug, PartialEq)]
pub struct Done {
    pub id: String,
    pub seq: i64,
}

#[derive(Serialize, Debug, PartialEq)]
pub struct Written {
    pub seq: i64,
    pub done: Vec<Done>,
    /// Somebody else was quicker: these are the versions that are there now. Nothing of theirs was overwritten.
    pub clash: Vec<Item>,
}

#[derive(Debug)]
pub enum Trouble {
    /// No such account, or not its token. Nobody is told which.
    Stranger,
    Full,
    Wrong(&'static str),
    Broken,
}

impl From<rusqlite::Error> for Trouble {
    fn from(e: rusqlite::Error) -> Self {
        eprintln!("database: {e}");
        Trouble::Broken
    }
}

pub type Result<T> = std::result::Result<T, Trouble>;

pub struct Store {
    db: Connection,
}

/// Names are hashes and keys written in base64url, nothing else.
fn plain(text: &str, least: usize, most: usize) -> bool {
    (least..=most).contains(&text.len()) && text.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

fn hash(token: &str) -> Vec<u8> {
    Sha256::digest(token.as_bytes()).to_vec()
}

impl Store {
    pub fn open(path: &str) -> Result<Store> {
        let db = Connection::open(path)?;
        db.pragma_update(None, "journal_mode", "WAL")?;
        db.pragma_update(None, "synchronous", "NORMAL")?;
        db.pragma_update(None, "secure_delete", "ON")?;
        db.pragma_update(None, "foreign_keys", "ON")?;
        db.execute_batch(
            "CREATE TABLE IF NOT EXISTS accounts (name TEXT PRIMARY KEY, token BLOB NOT NULL, seq INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
             CREATE TABLE IF NOT EXISTS versions (account TEXT NOT NULL REFERENCES accounts(name) ON DELETE CASCADE, seq INTEGER NOT NULL,
                 id TEXT NOT NULL, data TEXT NOT NULL, made INTEGER NOT NULL, gone INTEGER, PRIMARY KEY (account, seq)) WITHOUT ROWID;
             CREATE UNIQUE INDEX IF NOT EXISTS current ON versions (account, id) WHERE gone IS NULL;
             CREATE INDEX IF NOT EXISTS old ON versions (gone) WHERE gone IS NOT NULL;",
        )?;
        Ok(Store { db })
    }

    /// Opens an account. The same device may ask again, because an answer can get lost on the way.
    pub fn create(&mut self, account: &str, token: &str) -> Result<()> {
        if !plain(account, 22, 43) || !plain(token, 40, 64) {
            return Err(Trouble::Wrong("bad account or token"));
        }
        self.db.execute("INSERT OR IGNORE INTO accounts (name, token) VALUES (?, ?)", params![account, hash(token)])?;
        self.enter(account, token).map(|_| ())
    }

    /// The account's counter, for somebody who has its token.
    pub fn enter(&self, account: &str, token: &str) -> Result<i64> {
        let found: Option<(Vec<u8>, i64)> =
            self.db.prepare_cached("SELECT token, seq FROM accounts WHERE name = ?")?.query_row([account], |r| Ok((r.get(0)?, r.get(1)?))).optional()?;
        let (stored, seq) = found.ok_or(Trouble::Stranger)?;
        // Hashes of long random tokens: how long comparing them takes tells nothing that could be used.
        if stored == hash(token) { Ok(seq) } else { Err(Trouble::Stranger) }
    }

    pub fn delete(&mut self, account: &str) -> Result<()> {
        self.db.execute("DELETE FROM accounts WHERE name = ?", [account])?;
        // The journal beside the file still has it. Deleted means gone from the disk.
        self.db.query_row("PRAGMA wal_checkpoint(TRUNCATE)", [], |_| Ok(()))?;
        Ok(())
    }

    /// What is newer than a version, oldest first.
    pub fn since(&self, account: &str, seq: i64) -> Result<Answer> {
        self.read(account, "SELECT id, seq, data FROM versions WHERE account = ?1 AND seq > ?2 AND gone IS NULL ORDER BY seq", seq, seq)
    }

    /// How everything was at a moment of the last 30 days, a part at a time.
    pub fn at(&self, account: &str, moment: i64, after: i64) -> Result<Answer> {
        self.read(account, "SELECT id, seq, data FROM versions WHERE account = ?1 AND seq > ?2 AND made <= ?3 AND (gone IS NULL OR gone > ?3) ORDER BY seq", after, moment)
    }

    fn read(&self, account: &str, sql: &str, after: i64, moment: i64) -> Result<Answer> {
        let mut query = self.db.prepare_cached(sql)?;
        let mut rows = if query.parameter_count() == 3 { query.query(params![account, after, moment])? } else { query.query(params![account, after])? };
        let (mut items, mut size, mut more): (Vec<Item>, usize, bool) = (vec![], 0, false);
        while let Some(r) = rows.next()? {
            let item = Item { id: r.get(0)?, seq: r.get(1)?, data: r.get(2)? };
            size += item.data.len() + 100;
            if size > ANSWER && !items.is_empty() {
                more = true;
                break;
            }
            items.push(item);
        }
        drop(rows);
        // Halfway through, the counter is where this part ends.
        let seq = if more { items.last().map_or(after, |i| i.seq) } else { self.db.query_row("SELECT seq FROM accounts WHERE name = ?", [account], |r| r.get(0))? };
        Ok(Answer { seq, more, items })
    }

    /// Writes each item whose version is still the one it is based on. The others come back as they are now.
    pub fn write(&mut self, account: &str, changes: &[Change], now: i64) -> Result<Written> {
        if changes.iter().any(|c| !plain(&c.id, 16, 64) || c.data.is_empty() || c.data.len() > ITEM || !c.data.is_ascii()) {
            return Err(Trouble::Wrong("bad item"));
        }
        let tx = self.db.transaction()?;
        let mut seq: i64 = tx.query_row("SELECT seq FROM accounts WHERE name = ?", [account], |r| r.get(0))?;
        let (mut done, mut clash) = (vec![], vec![]);
        for c in changes {
            let there: Option<(i64, String)> = tx
                .prepare_cached("SELECT seq, data FROM versions WHERE account = ? AND id = ? AND gone IS NULL")?
                .query_row(params![account, c.id], |r| Ok((r.get(0)?, r.get(1)?)))
                .optional()?;
            let base = there.as_ref().map_or(0, |t| t.0);
            if let Some((seq, data)) = there {
                // The same again: its first answer got lost on the way.
                if data == c.data {
                    done.push(Done { id: c.id.clone(), seq });
                    continue;
                }
                if seq != c.base {
                    clash.push(Item { id: c.id.clone(), seq, data });
                    continue;
                }
                tx.prepare_cached("UPDATE versions SET gone = ? WHERE account = ? AND seq = ?")?.execute(params![now, account, base])?;
            }
            seq += 1;
            tx.prepare_cached("INSERT INTO versions (account, seq, id, data, made) VALUES (?, ?, ?, ?, ?)")?.execute(params![account, seq, c.id, c.data, now])?;
            done.push(Done { id: c.id.clone(), seq });
        }
        let (items, room): (i64, i64) =
            tx.query_row("SELECT count(*), coalesce(sum(length(data)), 0) FROM versions WHERE account = ? AND gone IS NULL", [account], |r| Ok((r.get(0)?, r.get(1)?)))?;
        if items > ITEMS || room > ROOM {
            return Err(Trouble::Full);
        }
        tx.execute("UPDATE accounts SET seq = ? WHERE name = ?", params![seq, account])?;
        // Old versions give way first, the oldest of them before the others.
        let mut old: i64 = tx.query_row("SELECT coalesce(sum(length(data)), 0) FROM versions WHERE account = ? AND gone IS NOT NULL", [account], |r| r.get(0))?;
        while old > ROOM {
            let (first, size): (i64, i64) =
                tx.query_row("SELECT seq, length(data) FROM versions WHERE account = ? AND gone IS NOT NULL ORDER BY gone, seq LIMIT 1", [account], |r| Ok((r.get(0)?, r.get(1)?)))?;
            tx.execute("DELETE FROM versions WHERE account = ? AND seq = ?", params![account, first])?;
            old -= size;
        }
        tx.commit()?;
        Ok(Written { seq, done, clash })
    }

    pub fn sweep(&mut self, now: i64) -> Result<()> {
        self.db.execute("DELETE FROM versions WHERE gone IS NOT NULL AND gone < ?", [now - KEPT])?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const A: &str = "aaaaaaaaaaaaaaaaaaaaaaaa";
    const T: &str = "tttttttttttttttttttttttttttttttttttttttttttt";

    fn store() -> Store {
        let mut s = Store::open(":memory:").unwrap();
        s.create(A, T).unwrap();
        s
    }
    fn change(id: &str, base: i64, data: &str) -> Change {
        Change { id: format!("{id:x<16}"), base, data: data.into() }
    }
    fn data(a: &Answer) -> Vec<&str> {
        a.items.iter().map(|i| i.data.as_str()).collect()
    }

    #[test]
    fn two_devices_never_overwrite_each_other_unknowingly() {
        let mut s = store();
        let w = s.write(A, &[change("a", 0, "one"), change("b", 0, "two")], 10).unwrap();
        assert_eq!((w.seq, w.done.len(), w.clash.len()), (2, 2, 0));
        let w = s.write(A, &[change("a", 1, "one from the phone")], 20).unwrap();
        assert_eq!(w.done[0].seq, 3);
        // The laptop didn't know yet. Its other item goes through all the same.
        let w = s.write(A, &[change("a", 1, "one from the laptop"), change("b", 2, "two again")], 21).unwrap();
        assert_eq!((w.clash[0].seq, w.clash[0].data.as_str(), w.done[0].seq), (3, "one from the phone", 4));
        assert_eq!(data(&s.since(A, 2).unwrap()), ["one from the phone", "two again"]);
        assert_eq!(s.since(A, 4).unwrap(), Answer { seq: 4, more: false, items: vec![] });
    }

    #[test]
    fn asking_twice_changes_nothing() {
        let mut s = store();
        s.create(A, T).unwrap();
        let first = s.write(A, &[change("a", 0, "one")], 10).unwrap();
        let again = s.write(A, &[change("a", 0, "one")], 11).unwrap();
        assert_eq!((again.seq, &again.done, again.clash.len()), (1, &first.done, 0));
    }

    #[test]
    fn a_mistake_can_be_taken_back_for_thirty_days() {
        let mut s = store();
        s.write(A, &[change("a", 0, "good"), change("b", 0, "fine")], 100).unwrap();
        s.write(A, &[change("a", 1, "ruined")], 200).unwrap();
        assert_eq!(data(&s.at(A, 150, 0).unwrap()), ["good", "fine"]);
        assert_eq!(data(&s.at(A, 250, 0).unwrap()), ["fine", "ruined"]);
        s.sweep(200 + KEPT).unwrap();
        assert_eq!(data(&s.at(A, 150, 0).unwrap()), ["good", "fine"]);
        s.sweep(201 + KEPT).unwrap();
        assert_eq!(data(&s.at(A, 150, 0).unwrap()), ["fine"]);
        assert_eq!(data(&s.since(A, 0).unwrap()), ["fine", "ruined"]);
    }

    #[test]
    fn nobody_gets_in_without_the_token() {
        let mut s = store();
        assert!(matches!(s.enter(A, &T.replace('t', "u")), Err(Trouble::Stranger)));
        assert!(matches!(s.enter("bbbbbbbbbbbbbbbbbbbbbbbb", T), Err(Trouble::Stranger)));
        // Nor does asking for an account that is there already.
        assert!(matches!(s.create(A, &T.replace('t', "u")), Err(Trouble::Stranger)));
        assert!(s.enter(A, T).is_ok());
        assert!(matches!(s.create("short", T), Err(Trouble::Wrong(_))) && matches!(s.create(A, "short"), Err(Trouble::Wrong(_))));
    }

    #[test]
    fn a_deleted_account_leaves_nothing() {
        let mut s = store();
        s.write(A, &[change("a", 0, "one")], 10).unwrap();
        s.write(A, &[change("a", 1, "two")], 11).unwrap();
        s.delete(A).unwrap();
        assert!(matches!(s.enter(A, T), Err(Trouble::Stranger)));
        assert_eq!(s.db.query_row("SELECT count(*) FROM versions", [], |r| r.get::<_, i64>(0)).unwrap(), 0);
    }

    #[test]
    fn large_answers_come_in_parts_and_rubbish_stays_out() {
        let mut s = store();
        let big = "x".repeat(ITEM);
        for n in 0..12 {
            s.write(A, &[change(&format!("n{n}"), 0, &format!("{n:02}{}", &big[2..]))], 10).unwrap();
        }
        let (mut at, mut got, mut parts) = (0, 0, 0);
        loop {
            let a = s.since(A, at).unwrap();
            (at, got, parts) = (a.seq, got + a.items.len(), parts + 1);
            if !a.more { break; }
        }
        assert_eq!((got, at), (12, 12));
        assert!(parts > 1);
        for bad in [change("a b", 0, "x"), change("a", 0, ""), change("a", 0, "é"), change("a", 0, &format!("{big}x"))] {
            assert!(matches!(s.write(A, &[change("good", 0, "x"), bad], 10), Err(Trouble::Wrong(_))));
        }
        assert_eq!(s.since(A, 12).unwrap(), Answer { seq: 12, more: false, items: vec![] });
    }
}
