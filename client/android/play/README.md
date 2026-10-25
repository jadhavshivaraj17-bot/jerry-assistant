# Play upload key

`upload_certificate.pem` is the public certificate for the Play upload key (alias `upload`). The private keystore `jerry-upload.jks` and `key.properties` are gitignored. They are attached to the `v0.1.1-test` GitHub release, and they can be supplied to CI as Actions secrets. See `docs/PLAY_STORE.md`.

Do not commit `jerry-upload.jks`.
