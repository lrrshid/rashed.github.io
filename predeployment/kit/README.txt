CAPABILITY PORTFOLIO COMMAND - OFFLINE INSTALL KIT (air-gapped Linux VM with Docker)
=====================================================================================
Everything the VM needs is in this folder: nothing is downloaded there. VERSION.txt says what this kit holds.

WHAT IS IN THIS FOLDER
  install.sh                          checks, loads, builds and starts everything (run it again after any change)
  app.sh                              everyday commands (status, logs, restart, check, backup, flask ..., new-key)
  kit.conf.example                    HOW it runs: http test, HTTPS with the kit's nginx, or the VM's own nginx
  app.env.example                     the app's settings for real use: built-in database or Oracle (without app.env:
                                      the demo)
  ldap.env.example                    the directory (LDAP) in a file - only if not done in the app's Settings
  python-3.12.10-slim-bookworm.tar    Docker image: the Python base the app is built on
  nginx-1.27.3-alpine.tar             Docker image: nginx, the HTTPS front (MODE=https)
  app/                                the app (backend, frontend, database scripts), its Python packages (wheels/,
                                      including ldap3 for the directory and oracledb, which needs no Oracle client)
                                      and its Dockerfile
  nginx/nginx-docker.conf             nginx settings for the kit's nginx container (MODE=https; no editing needed)
  nginx/cpc.conf                      nginx settings for nginx already installed on the VM (MODE=nginx-host)
  nginx/certs/                        the HTTPS certificate and key go here (README.txt in it)
  ca/                                 the company CA certificate for ldap.env (README.txt in it)
  docs/                               SETTINGS.md (directory, certificates, databases), LDAP_IT_MANUAL.md,
                                      oracle-migration.md (the DBA's guide), IT_REQUEST.md (what to ask IT)
  app/db/oracle/                      the DBA's schema scripts V001... in order, and runtime-grants.sql (the grants)
  SHA256SUMS, platform.txt            checksums of every file (install.sh refuses a damaged copy); the CPU type


0. WHAT THE VM NEEDS (ask IT; docs/IT_REQUEST.md)
  - Linux 64-bit with Docker Engine running (docker info works). Docker Compose is NOT needed.
  - The CPU type in platform.txt (normally linux/amd64 = x86_64; check with  uname -m).
  - 2 CPU cores and 4 GB memory at least; 2 GB free disk for the images, plus the data (documents up to 20 MB each).
  - The time synchronised (NTP): sign-in sessions depend on it.
  - Network, only for what you use:
       users -> VM        443 and 80 (MODE=https / nginx-host)  or  8082 (MODE=http)
       VM -> Oracle       usually 1521                VM -> domain controller   636 (ldaps) or 389 (starttls)
  - DNS: a name for the app (e.g. cpc.company.local) pointing to the VM, and names for the domain controllers /
    Oracle. Where DNS does not know a name, ADD_HOSTS in kit.conf fills the gap.


1. COPY THE KIT TO THE VM
  Copy the whole folder (USB, then MobaXterm's Sftp tab: drag it into /home/<you>/). Then, in an SSH session:
       cd ~/cpc-kit
  If Docker says "permission denied" in any step below, put  sudo  in front (sudo bash install.sh).


2. FIRST TRY: THE DEMO OVER HTTP (5 minutes, no settings)
       bash install.sh
  It ends with the address, e.g.  http://10.0.0.5:8082   Sign in with a test account (password  Mock-Pass-123):
       mock.admin      system administrator              mock.commander   commander
       mock.capdev     head of capability development    mock.security    head of security
       mock.unmanned   head of unmanned systems          mock.pm          project manager
       mock.user       user (add and view only)
  The demo is a fictional world (departments, assets, projects, KPI history) made on its first start.
  Other PCs cannot open it? Open the port:  sudo ufw allow 8082/tcp   (RHEL/Rocky:
       sudo firewall-cmd --add-port=8082/tcp --permanent && sudo firewall-cmd --reload)
  Port 8082 busy?  PORT=9090 bash install.sh   (or PORT= in kit.conf)
  The test accounts exist ONLY in the demo (no app.env). Their password is published: never for real data.


3. HTTPS
  cp kit.conf.example kit.conf ; nano kit.conf      and choose ONE:

  A) MODE=https  - the kit's own nginx container (the VM has no nginx, ports 80/443 are free)
       1. The certificate from IT into nginx/certs/ as server.crt (with the chain) and server.key (nginx/certs/README.txt
          explains .pfx files). For a test before IT's arrives:  bash app.sh self-signed <cpc.company.local>
       2. bash install.sh       (checks the certificate with nginx before switching; ends with "nginx answers over HTTPS")
       3. Open ports:  sudo ufw allow 80/tcp ; sudo ufw allow 443/tcp   (RHEL/Rocky:
          sudo firewall-cmd --add-service=http --add-service=https --permanent && sudo firewall-cmd --reload)
     Ports 80/443 taken (install.sh says so before changing anything)? Use B, or HTTPS_PORT=8443 HTTP_PORT=8088.

  B) MODE=nginx-host  - nginx already installed on the VM (e.g. it also serves other apps)
       1. sudo mkdir -p /etc/nginx/certs
          sudo cp server.crt /etc/nginx/certs/cpc.crt
          sudo cp server.key /etc/nginx/certs/cpc.key ; sudo chmod 600 /etc/nginx/certs/cpc.key
       2. sudo cp nginx/cpc.conf /etc/nginx/conf.d/
          sudo nano /etc/nginx/conf.d/cpc.conf      (replace <cpc.company.local>, 2 places)
          sudo nginx -t && sudo systemctl reload nginx
       3. bash install.sh       (the app now listens on 127.0.0.1:8082 only; everyone goes through nginx)
     "502 Bad Gateway" on RHEL/Rocky: SELinux stops nginx reaching the app:  sudo setsebool -P httpd_can_network_connect 1

  Either way open  https://<cpc.company.local>  - that name must point to the VM (DNS) and be in the certificate.


4. REAL USE: THE BUILT-IN DATABASE OR ORACLE (app.env)
  Two choices (app.env.example has both blocks):
    A. Built-in: one database file in the Docker volume "cpc-data". Nothing to ask the DBA; back it up with app.sh
       backup (section 8). It starts EMPTY (never the demo's records). Can move to Oracle later (docs/SETTINGS.md).
    B. Oracle: the DBA (docs/oracle-migration.md) runs every app/db/oracle/V0xx script in order as the schema owner
       (e.g. CPC_OWNER) on an EMPTY schema, then app/db/oracle/runtime-grants.sql for the app account (e.g. CPC_APP).
       The app refuses to start on a database that holds the demo data.
  Then:
  a. cp app.env.example app.env ; chmod 600 app.env
     bash app.sh new-key          -> paste into SETTINGS_KEY, and keep a copy safely with IT
     nano app.env                 -> every <...>: SETTINGS_KEY, BREAK_GLASS_USERNAME; for Oracle also block B (ORACLE_*)
  b. bash install.sh              (refuses leftover <...>; refuses to start if the DBA's tables do not match)
  c. bash app.sh check            -> "Schema OK"
     bash app.sh flask setup-database --admin <your username>    (the first system administrator, its password asked
                                  twice, and the standard lists: departments, categories, statuses, workflows ...)
     bash app.sh flask set-break-glass-password       (the emergency administrator named in BREAK_GLASS_USERNAME)
  d. Sign in as that administrator; add people in Settings > Users (one by one, or Import from Excel).
  Use HTTPS (section 3) with app.env: over plain http nobody stays signed in (app.env.example explains the test switch).


5. SIGN-IN WITH THE COMPANY DIRECTORY (LDAP / Active Directory)
  The app already contains everything for LDAP (ldap3): only IT's values and the company CA certificate are needed.
  Ask IT (docs/IT_REQUEST.md, docs/LDAP_IT_MANUAL.md): the domain controller names, ldaps 636 or starttls 389, the base
  OU of the staff accounts, a read-only service account and its password, and the company root CA certificate.

  Usual way - in the app, as a system administrator (kept in the database, encrypted; survives updates):
     1. BREAK_GLASS_USERNAME set and its password made (section 4c): needed before switching the sign-in method.
     2. Add your own Windows username (e.g. U12345) as a system administrator in Settings > Users first: after the
        switch the app's own passwords stop working (except the break-glass account).
     3. Settings > Network and certificates: approve each domain controller (host, port, purpose LDAP), then upload
        the company CA certificate.
     4. Settings > Sign-in and directory: the values, test with a real username, apply, then switch the sign-in method
        to the directory. Details: docs/SETTINGS.md.
  Alternative - in a file (if IT prefers):
     cp ldap.env.example ldap.env ; chmod 600 ldap.env ; nano ldap.env      (its header has the steps and the rules:
     no quotes; LDAP_CA_FILE=/app/ca/<file> with the file in ca/)
     bash install.sh ; bash app.sh check-ldap U12345    (every line OK; "Settings file ... NOT FOUND" is normal in the
     kit: Docker gives the values to the app). Then AUTH_MODE=ldap in ldap.env and bash install.sh. (A sign-in method
     chosen in Settings > Sign-in and directory wins over AUTH_MODE: use one way or the other, not both.)
  The people still have to be added in Settings > Users (by Windows username); roles and departments are given in the
  app. If nobody can sign in any more:  bash app.sh flask settings-recover --as <admin> --sign-in local


6. EVERYDAY COMMANDS
     bash app.sh status                  bash app.sh logs   (logs nginx)        bash app.sh restart | stop | start
     bash app.sh check                   bash app.sh backup                     bash app.sh flask --help
  After changing app.env, ldap.env, kit.conf, a certificate or a CA file:   bash install.sh   (keeps the data)
  The containers start again by themselves after a reboot of the VM.
  Daily jobs (crontab -e, as a user allowed to run docker; with sudo: sudo crontab -e). The KPI snapshot feeds the
  month / quarter / year trends; the scheduled reports land in Reports > Report history:
     15 1 * * * cd /home/<you>/cpc-kit && bash app.sh flask take-snapshot  >> jobs.log 2>&1
     30 1 * * * cd /home/<you>/cpc-kit && bash app.sh flask run-schedules  >> jobs.log 2>&1
     45 1 * * * cd /home/<you>/cpc-kit && bash app.sh flask purge-sessions >> jobs.log 2>&1
      0 2 * * * cd /home/<you>/cpc-kit && bash app.sh backup               >> jobs.log 2>&1


7. UPDATING TO A NEW KIT (VERSION.txt says which; the data stays in Oracle, or in the volume "cpc-data")
  1. bash app.sh backup                                  (built-in database: a copy before anything changes)
  2. Database: with Oracle, if the new kit has a newer app/db/oracle/V0xx script than the database, the DBA runs only
     the new ones, once each, in order, and runtime-grants.sql again. The built-in database updates itself at start.
  3. mv ~/cpc-kit ~/cpc-kit-old                          (keep the old kit for going back)
  4. Copy the new cpc-kit folder to /home/<you>/
  5. Bring your files across (only those you have):
       cd ~/cpc-kit-old && cp -p app.env ldap.env kit.conf ~/cpc-kit/ 2>/dev/null ; \
       cp -p nginx/certs/server.* ~/cpc-kit/nginx/certs/ 2>/dev/null ; cp -p ca/*.c* ca/*.pem ~/cpc-kit/ca/ 2>/dev/null ; \
       cp -rp backups ~/cpc-kit/ 2>/dev/null
  6. cd ~/cpc-kit && bash install.sh                     then  bash app.sh check  ("Schema OK")
  Going back:  cd ~/cpc-kit-old && bash install.sh   (Oracle: only if no new database script was run, or the DBA
  restored it; built-in: bash app.sh restore backups/<the backup of step 1>, as the new version may have changed it)

  An older install of this app NOT made with this kit (already on port 8082, under another container name):
  install.sh stops and names its container. Then:
  1. Note where its data is:  docker inspect <old> --format '{{json .Mounts}}'   and which settings it runs with
     (Oracle: the same ORACLE_* and SETTINGS_KEY go in app.env, and the data is simply there).
  2. docker update --restart=no <old> && docker stop <old>   (stopped, not removed: going back is  docker start <old>;
     --restart=no so that a reboot does not start it again and take port 8082 first)
  3. bash install.sh. A built-in database of the old install is not in the new volume cpc-data: copy it in once with
     the app stopped (bash app.sh stop), as root, from the folder in step 1, e.g.
       docker run --rm --user 10001:10001 -v <old folder>:/old:ro,z -v cpc-data:/app/data --entrypoint sh cpc:local \
         -c 'cp -r /old/. /app/data/ && ls -l /app/data'
     then set DEMO_DB_PATH in app.env to that database's file name (/app/data/<file>.db; an install made with the
     project's deployment/install.sh: /opt/cpc/data, file cpc.db, its SETTINGS_KEY in /opt/cpc/app.env) and
     bash install.sh.
     The old SETTINGS_KEY (or its data/settings.key, copied with the rest) must come along, or the passwords saved in
     Settings must be typed again.


8. BACKUPS
  bash app.sh backup   writes backups/cpc-data-<date>.tar.gz: the built-in database (a consistent copy, even while the
  app runs), the uploaded documents, the scheduled reports. Kept 14 days; copy them off the VM.
  bash app.sh restore backups/cpc-data-<date>.tar.gz   puts one back (stops the app, saves the current data first as
  backups/before-restore-<date>.tar.gz, then starts the app).
  Oracle: the DBA backs up the records and Settings; the documents and reports are still in the volume (app.sh backup).
  app.env (with SETTINGS_KEY), ldap.env and the certificate + key: with IT's other secrets. Without SETTINGS_KEY the
  passwords saved in Settings must be typed again.


9. WHEN SOMETHING IS WRONG
  install.sh stops with an ERROR before changing anything: it says what to fix (port busy, a <...> left, certificate).
  "files are damaged"            copy the kit folder again (compare sizes); a file you changed on purpose: SKIP_CHECKSUMS=1
  "This kit is for amd64 CPUs"   the VM is ARM: on the PC  scripts\update_kit.ps1 -Platform linux/arm64
  The app does not become healthy  install.sh shows its log: a setting it names is the one to fix in app.env / ldap.env
  "this database holds the demo data"   Oracle must start empty: the DBA gives a clean schema (docs/oracle-migration.md)
  "This database already has accounts"  setup-database was run before: add people in Settings > Users
  "The company directory cannot be reached"   the VM cannot reach port 636/389 of the domain controller (firewall, DNS:
                                 ADD_HOSTS in kit.conf), or the name is not the one in the controller's certificate
  "certificate verify failed"    the CA certificate is not the one that signed the server's certificate: ask IT for the
                                 root (and issuing) CA
  Browser certificate warning    the address typed must be the name in the certificate; the chain must be in server.crt
  Signed in, then thrown out at once   plain http with app.env: use HTTPS (section 3)
  Everybody locked out together  "Too many sign-in attempts": behind nginx TRUSTED_PROXY_COUNT=1 must be in app.env
  Slow under load                raise APP_THREADS in app.env (and ORACLE_POOL_MAX with it: tell the DBA)
