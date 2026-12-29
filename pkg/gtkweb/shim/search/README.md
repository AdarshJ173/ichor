These files come from Office Commun's Search under the [MIT license](LICENSE).

- [woelper/Search, Linux port](https://github.com/woelper/Search/tree/8509d70f6e5644620ae351451580f11add092712/Sources) supplies the C bridge and GTK stylesheet.
- [Search 1.0.31 source snapshot](https://github.com/driceroland/Search/tree/92ae8dfb771c00b4b7eb3764d0001888b1a53f38/Sources/Search) supplies the reader extraction script, typography and built-in WebKit content rules from Reader, Shield, YouTubeAds and SoundCloudAds. We export the declarative rules without the site-specific page scripts. The reader uses the system colour scheme.

To reproduce, run `python3 tools/import-search.py /path/to/linux-port /path/to/Search` with both revisions in the respective Git object stores and Swift 6 on PATH. Building Ichor itself requires no Swift installation.
