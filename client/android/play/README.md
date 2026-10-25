# Play upload key

`upload_certificate.pem` is the public certificate for the Play upload key (alias `upload`). The private keystore and `key.properties` are gitignored. CI reads them from the `JERRY_ANDROID_*` Actions secrets. The owner keeps a backup in a password manager. Neither the keystore nor the password is a release asset. See `docs/PLAY_STORE.md`.

Do not commit `jerry-upload.jks`.
