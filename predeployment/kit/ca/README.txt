COMPANY CA CERTIFICATES (only for ldap.env)

Only needed when the directory is set in ldap.env. With Settings > Network and certificates (the usual way) the CA
certificate is uploaded in the browser and kept in the database instead: nothing goes here.

Put the company CA certificate here: the one that signed the domain controllers' certificates. Ask IT for the
"root CA" (and the issuing CA, if there is one): .crt, .cer or .pem, Base-64 (PEM) or binary (DER).
  ca/company-ca.crt     ->  in ldap.env:  LDAP_CA_FILE=/app/ca/company-ca.crt

install.sh gives this folder to the app read-only (as /app/ca) and makes the files readable: CA certificates are
public, never put a private key here.
