//! Keeps the sealed things of Ichor's users in step between their devices. One program, one file, and nothing in it that
//! says whose things they are or what they say. The protocol is in `research/sync.md`.
//!
//! usage: ichor-sync [--file PATH] [--on ADDRESS] [--closed]
//! It speaks plain HTTP and belongs behind something that speaks TLS. With --closed nobody can open a new account.
mod store;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, FromRequestParts, Query, State},
    http::{HeaderMap, StatusCode, header, request::Parts},
    response::{IntoResponse, Response},
    routing::get,
};
use serde::Deserialize;
use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use store::{Answer, Change, Store, Trouble, Written};
use tokio::sync::watch;

/// A device that waits for news is answered after this long at the latest, before anything on the way hangs up.
const WAIT: u64 = 50;
const BODY: usize = 4 * 1024 * 1024;
const CHANGES: usize = 500;

#[derive(Clone)]
struct App {
    store: Arc<Mutex<Store>>,
    /// Devices that wait, by account. Gone with the last of them.
    waiting: Arc<Mutex<HashMap<String, watch::Sender<i64>>>>,
    closed: bool,
}

fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs() as i64)
}

impl IntoResponse for Trouble {
    fn into_response(self) -> Response {
        match self {
            Trouble::Stranger => (StatusCode::UNAUTHORIZED, "no such account").into_response(),
            Trouble::Full => (StatusCode::INSUFFICIENT_STORAGE, "this account is full").into_response(),
            Trouble::Wrong(why) => (StatusCode::BAD_REQUEST, why).into_response(),
            Trouble::Broken => (StatusCode::INTERNAL_SERVER_ERROR, "try again later").into_response(),
        }
    }
}

impl App {
    /// The database waits for the disk, and nobody else should have to.
    async fn ask<T: Send + 'static>(&self, what: impl FnOnce(&mut Store) -> store::Result<T> + Send + 'static) -> store::Result<T> {
        let store = self.store.clone();
        tokio::task::spawn_blocking(move || what(&mut store.lock().unwrap_or_else(|e| e.into_inner()))).await.unwrap_or(Err(Trouble::Broken))
    }

    fn tell(&self, account: &str, seq: i64) {
        let mut all = self.waiting.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(tx) = all.get(account) && tx.send(seq).is_err() {
            all.remove(account);
        }
    }

    fn listen(&self, account: &str) -> watch::Receiver<i64> {
        self.waiting.lock().unwrap_or_else(|e| e.into_inner()).entry(account.into()).or_insert_with(|| watch::channel(0).0).subscribe()
    }

    fn leave(&self, account: &str) {
        let mut all = self.waiting.lock().unwrap_or_else(|e| e.into_inner());
        if all.get(account).is_some_and(|tx| tx.receiver_count() == 0) {
            all.remove(account);
        }
    }
}

/// `Authorization: Bearer ACCOUNT.TOKEN`
struct Key {
    account: String,
    token: String,
}

impl<S: Sync> FromRequestParts<S> for Key {
    type Rejection = Trouble;
    async fn from_request_parts(parts: &mut Parts, _: &S) -> Result<Self, Trouble> {
        let line = parts.headers.get(header::AUTHORIZATION).and_then(|v| v.to_str().ok()).and_then(|v| v.strip_prefix("Bearer "));
        let (account, token) = line.and_then(|l| l.split_once('.')).ok_or(Trouble::Stranger)?;
        Ok(Key { account: account.into(), token: token.into() })
    }
}

async fn create(State(app): State<App>, key: Key) -> store::Result<StatusCode> {
    let closed = app.closed;
    app.ask(move |s| if closed { s.enter(&key.account, &key.token).map(|_| ()) } else { s.create(&key.account, &key.token) }).await?;
    Ok(StatusCode::NO_CONTENT)
}

/// Says twice that it means it: in a header that nothing sends by accident.
async fn delete(State(app): State<App>, headers: HeaderMap, key: Key) -> store::Result<StatusCode> {
    if headers.get("x-delete-everything").is_none_or(|v| v != "yes") {
        return Err(Trouble::Wrong("say x-delete-everything: yes"));
    }
    app.ask(move |s| { s.enter(&key.account, &key.token)?; s.delete(&key.account) }).await?;
    Ok(StatusCode::NO_CONTENT)
}

#[derive(Deserialize)]
struct Since {
    #[serde(default)]
    since: i64,
    /// Seconds to wait when there is nothing new.
    #[serde(default)]
    wait: u64,
    /// Instead of what is new: how everything was then, in Unix seconds.
    at: Option<i64>,
}

async fn read(State(app): State<App>, key: Key, Query(q): Query<Since>) -> store::Result<Json<Answer>> {
    let (account, since) = (key.account.clone(), q.since);
    // Listening begins before looking, so nothing slips through in between.
    let mut news = (q.wait > 0 && q.at.is_none()).then(|| app.listen(&account));
    let look = {
        let account = account.clone();
        move |s: &mut Store| match q.at {
            Some(moment) => s.at(&account, moment, since),
            None => s.since(&account, since),
        }
    };
    let first = { let look = look.clone(); app.ask(move |s| { s.enter(&key.account, &key.token)?; look(s) }).await };
    let answer = match (first, &mut news) {
        (Ok(a), Some(news)) if a.items.is_empty() => {
            let came = tokio::time::timeout(Duration::from_secs(q.wait.min(WAIT)), news.changed()).await;
            if came.is_ok() { app.ask(look).await } else { Ok(a) }
        }
        (first, _) => first,
    };
    if news.take().is_some() {
        app.leave(&account);
    }
    answer.map(Json)
}

#[derive(Deserialize)]
struct Changes {
    items: Vec<Change>,
}

async fn write(State(app): State<App>, key: Key, Json(body): Json<Changes>) -> store::Result<Json<Written>> {
    if body.items.len() > CHANGES {
        return Err(Trouble::Wrong("too many at once"));
    }
    let account = key.account.clone();
    let out = app.ask(move |s| { s.enter(&key.account, &key.token)?; s.write(&key.account, &body.items, now()) }).await?;
    if !out.done.is_empty() {
        app.tell(&account, out.seq);
    }
    Ok(Json(out))
}

fn app(store: Store, closed: bool) -> Router {
    let app = App { store: Arc::new(Mutex::new(store)), waiting: Default::default(), closed };
    let sweeper = app.clone();
    tokio::spawn(async move {
        let mut hour = tokio::time::interval(Duration::from_secs(3600));
        loop {
            hour.tick().await;
            let _ = sweeper.ask(|s| s.sweep(now())).await;
        }
    });
    Router::new()
        .route("/", get(|| async { "Ichor sync. Everything here is sealed, and only its owners have the key.\n" }))
        .route("/v1/account", axum::routing::put(create).delete(delete))
        .route("/v1/items", get(read).post(write))
        .layer(DefaultBodyLimit::max(BODY))
        .with_state(app)
}

#[tokio::main]
async fn main() {
    let (mut file, mut on, mut closed) = ("ichor-sync.db".to_string(), "127.0.0.1:8377".to_string(), false);
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match (a.as_str(), a == "--closed") {
            (_, true) => closed = true,
            ("--file", _) => file = args.next().expect("--file needs a path"),
            ("--on", _) => on = args.next().expect("--on needs an address"),
            _ => { eprintln!("usage: ichor-sync [--file PATH] [--on ADDRESS] [--closed]"); std::process::exit(2) }
        }
    }
    let store = Store::open(&file).unwrap_or_else(|_| { eprintln!("can't open {file}"); std::process::exit(1) });
    let listener = tokio::net::TcpListener::bind(&on).await.unwrap_or_else(|e| { eprintln!("can't listen on {on}: {e}"); std::process::exit(1) });
    println!("listening on {}", listener.local_addr().map_or(on, |a| a.to_string()));
    axum::serve(listener, app(store, closed)).with_graceful_shutdown(async {
            let mut end = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate()).expect("signals");
            tokio::select! { _ = end.recv() => (), _ = tokio::signal::ctrl_c() => () }
        }).await.expect("serving");
}
