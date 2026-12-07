THE HTTPS CERTIFICATE (kit.conf MODE=https)

Put two files from IT here. They are never in the kit you copy from the PC, and never sent anywhere:

  server.crt   the certificate for the address people type (e.g. cpc.company.local), FOLLOWED BY the company's
               intermediate certificate(s), in PEM (text starting with -----BEGIN CERTIFICATE-----)
  server.key   its private key, PEM, WITHOUT a password:   chmod 600 server.key

IT often sends a .pfx / .p12 file instead. Convert it on a machine with openssl (it asks the .pfx password):
  openssl pkcs12 -in cert.pfx -clcerts -nokeys -out server.crt
  openssl pkcs12 -in cert.pfx -cacerts -nokeys >> server.crt          (adds the chain)
  openssl pkcs12 -in cert.pfx -nocerts -nodes  -out server.key
A .cer in binary (DER) form:   openssl x509 -inform der -in cert.cer -out server.crt

The address in the certificate must be the one people type, or the browser warns.
Until IT's certificate arrives, for a test only (browsers warn):   bash app.sh self-signed <address>
After replacing the files:   bash install.sh   (it checks them with nginx before switching)

MODE=nginx-host (the VM's own nginx) does not use this folder: README.txt, "HTTPS".
