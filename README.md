# <img src="assets/NSS-128x128.png" align="left" />LupuServ

[![.NET](https://github.com/nefarius/LupuServ/actions/workflows/dotnet.yml/badge.svg)](https://github.com/nefarius/LupuServ/actions/workflows/dotnet.yml)

E-Mail to SMS Gateway service for Lupusec XT1 alarm system

## Motivation

I happened to know an owner of the very early central alarm system Lupusec XT1 from the German
company [Lupus Electronics](https://www.lupus-electronics.de/en/), which was declared End Of Life several years ago
and doesn't receive firmware updates anymore. It appears that the manufacturer isn't particularly proud of this early
revision, as it has become impossible to find resources about it on the company websites. You can still find the **XT1
Plus** which is *not* the system I'm talking about, but a newer platform.

The system offers a few methods of notifying the outside world about an alarm event, the one in question being able to
send a classic SMS message to a maximum of two phone numbers. APIs tend to change or become deprecated, and without
firmware updates, there isn't much one can do. Which is exactly what happened here; the SMS gateway implementation
broke,
and thanks to this thing not provide any logs or sources, who knows why. This leaves us with a few different channels to
grab events from: Contact-ID (which I have no idea what that is and what to do with it) and E-Mail.

I decided to abuse the E-Mail functionality to receive alarm (and status change) events by faking an SMTP-Server, which
in turn transforms the mail body and sends it to an SMS gateway in proxy. The application uses .NET 10 LTS and is designed
as a Worker compatible with Docker, so it should run on any supported Linux system.

## Supported Systems

The solution has been developed for and tested with the Lupusec XT1 (**not** Plus!) central station running Firmware
version **1.0.89** and LupuServ hosted on a Raspberry Pi 2 Model B Rev 1.1 (ARM32). Currently, two SMS gateway providers
are implemented: [CM.com](https://www.cm.com/about-cm/) and [ClickSend](https://www.clicksend.com/eu/) so you need a
registered account and top up a minimum balance for either of those.

## Features

- Can send messages to more than two recipients (limit of original firmware)
- Stores status changes and alarm events in [PostgreSQL](https://www.postgresql.org/)
    - The example compose file runs Postgres on the same host (official images still
      publish `linux/arm/v7` for Raspberry Pi 2)
    - Persistence is queued in the background so a remote or unavailable database never
      delays alarm SMS delivery
    - You can point `ConnectionStrings:Events` at an off-site host instead (see compose
      comments and the notes below) to keep a log away from the monitored premises
- **New:** Can forward alarm, status, sensor and system messages to any device via [Gotify](https://gotify.net/)!

## Limitations

Some shortcuts have been taken on purpose while developing this proxy application. As of now, I have no plans to rectify
them or focus on additional features.

- SMTP-Server doesn't use authentication, it accepts any username and password
    - This solution is meant to be operated in a firewall-protected private network, and without forced TLS protection
      plaintext authentication is a useless "security" measure anyway. It can be added quite easily though, consult the
      documentation of the SMTP library.
- SMS gateway failures are logged, but no other notification happens
    - SMS delivery errors can occur, like if the credit of the used account is depleted, this should be delivered to
      technical personnel via some way.
- Basic rate limits to mitigate SMS-bombing
    - There's a rate limit in place for alarm mails to protect against unintended message spam. A shortcoming of the
      current implementation is that once the rate limit is hit, the message is dropped and not re-sent.
- Only **German language** is supported and tested
    - I only have access to a German system. From my understanding, the language is hard-coded in
      whatever firmware is applied and can't be changed, and I am not aware of the availability of other languages. As a
      result, the message parsers created via reverse engineering currently only work with the German firmware variant.

## How to build

CI builds `ghcr.io/nefarius/lupuserv` for `linux/amd64`, `linux/arm64`, and `linux/arm/v7`. Pull
`:latest` for the default-branch build, or use a commit tag (`:sha-<full-commit>`) for reproducible deployments.
To build a local image for the Raspberry Pi 2:

```bash
docker buildx build --platform linux/arm/v7 --load -t lupuserv:local .
```

For managed builds and tests, run `dotnet test -c Release` with the SDK selected by `global.json`.
Set `LUPUSERV_TEST_POSTGRES` to a test database connection string to exercise the PostgreSQL store as CI does.
The image runs as the non-root .NET `app` user (UID 1654). On Linux, grant UID 1654 read access
to the mounted settings file (for example with an ACL); do not make a file containing credentials
world-readable. Set `Service:Port` to an unprivileged container port and map the external port in Compose.

## How to set up

You can choose one of the supported SMS Gateway Providers outlined below:

<details>

<summary>Using CM.com</summary>

- Register an account with [CM.com](https://www.cm.com/)
    - Remember to respond to verification SMS and mail
    - Add a balance of at least 15€ (as of time of writing) to unlock the Messaging gateway channel (which allows
      sending messages)
    - Get the Product token/API key for the Messaging gateway

</details>

<details>

<summary>Using ClickSend</summary>

- Register an account with [ClickSend](https://www.clicksend.com/eu/)
    - Get the API Credentials (Username and Token) by clicking the key icon on the top right of your Dashboard

</details>

- Build and deploy this solution to a system of your choice
    - For example, install Docker CE on a Raspberry Pi 2 and use the provided compose-file to permanently run it as a
      container. There's plenty of documentation out there on how to do that, so I will not go into details here.
        1) Rename `docker-compose.example.yml` to `docker-compose.yml` and adjust its content accordingly
        2) Rename `appsettings.example.json` to `appsettings.json` and adjust content according to your environment
           (the database name and credentials live in `ConnectionStrings:Events`; there is no separate
           `Service:DatabaseName` setting anymore). Compose `POSTGRES_USER`, `POSTGRES_PASSWORD`, and
           `POSTGRES_DB` must match the Username, Password, and Database values in that connection string.
        3) Run: `docker-compose up -d`
- **Optional: host PostgreSQL elsewhere** (NAS, VPS, managed service). Remove the `lupuserv-postgres`
  service and its `depends_on` from the compose file, then set `ConnectionStrings:Events` to the remote
  host. Prefer WireGuard or Tailscale and keep port 5432 off the public internet. If you must expose
  Postgres directly, use `SSL Mode=VerifyFull` with a root certificate — `SSL Mode=Require` encrypts
  without validating the server certificate. Mount the CA into the app container at the same path as
  `Root Certificate` (the example compose file uses `/path/to/ca.crt`, e.g.
  `./certs/ca.crt:/path/to/ca.crt:ro`). Short timeouts (`Timeout=5;Command Timeout=10`) are
  recommended so a dead link does not park the background writer.
- Configure the E-Mail settings on the XT1 web interface as shown below (I only had access to a German UI, so it might
  look different on your system):
  ![Settings](./assets/ygJiBqVo8R.png)
- You can use the Test E-Mail function and should be able to see it appear in the logs
- **Optional:** to get Arm/Home/Disarm events sent as status messages, you need to explicitly enable them in the PIN
  Codes settings:  
  ![PIN-Codes](./assets/D4JOzRXITd.png)

## Remote PostgreSQL example
`deploy/postgres/compose.yaml` initializes separate app and backup roles on an empty data directory.
Set `POSTGRES_BIND_IP` to the database host's private address and provide distinct
`POSTGRES_ADMIN_PASSWORD`, `POSTGRES_APP_PASSWORD`, and `POSTGRES_BACKUP_PASSWORD` in a private
Compose environment file. Set `ConnectionStrings:Events` in the worker to use the `lupuserv` role.
Replace the example `192.0.2.10/32` in `deploy/postgres/pg_hba.conf` with the worker's private source
address as seen by PostgreSQL (after any NAT). That single-host rule applies only to `lupuserv`;
`lupuserv_backup` uses the broader `samenet` rule for directly connected subnets, including the
private Compose network. Keep port 5432 off the WAN. The example uses the `postgres-backup-local`
project's daily backup scheduler.

### Upgrade an existing PostgreSQL deployment
Back up the database, preserve any deployment-specific HBA rules, and schedule a maintenance
window. Keep the existing `./data` directory. Put the current or intended app and backup passwords
in the private Compose environment file; the script sets both role passwords to those values.
Changing `POSTGRES_ADMIN_PASSWORD` in the environment does not reset an existing admin password.

From `deploy/postgres` (or its deployed copy), stop the app and backup clients, then run:

```bash
docker compose stop backup
docker compose up -d --wait postgres
docker compose exec -T -u postgres postgres psql -X -U postgres -d lupuserv-events \
  -f /docker-entrypoint-initdb.d/10-init-roles.sql
```

PostgreSQL skips entrypoint initialization on an existing data directory, so the explicit `psql`
step is required. If the `events` table was created by a different role, transfer that table to the
app role before restarting the app:

```bash
docker compose exec -T -u postgres postgres psql -X -v ON_ERROR_STOP=1 \
  -U postgres -d lupuserv-events -c 'ALTER TABLE public.events OWNER TO lupuserv;'
```

Update the worker connection string if the credentials changed, restart the worker, then start the
backup service with `docker compose up -d backup` and verify a backup with
`docker compose exec -T backup /backup.sh`.

## Migrate from FerretDB v1
Use SQLite's backup API to make a consistent snapshot, or stop the old writer and copy the
database with any remaining WAL. Keep the original data and configuration for rollback. With Python
3.9 or newer linked against SQLite 3.37 or newer, run:

```bash
python3 scripts/migrate_ferretdb_sqlite_to_postgres.py snapshot.sqlite \
  --legacy-timezone Europe/Vienna --dry-run
```

Use the site's timezone for old string-valued dates. Empty legacy dates use the ObjectId creation
time and are marked in `legacy_timestamp_source`. After the new build has initialized `events`,
run this from an authorized host, replacing the address with your private PostgreSQL endpoint.
Provide the PostgreSQL password via a protected `.pgpass` file or another standard libpq mechanism.

```bash
set -o pipefail
python3 scripts/migrate_ferretdb_sqlite_to_postgres.py snapshot.sqlite \
  --legacy-timezone Europe/Vienna --emit-sql |
  psql -X -v ON_ERROR_STOP=1 -h YOUR_PRIVATE_POSTGRES_HOST -U lupuserv -d lupuserv-events
```

Keep the SQL stream private: it contains event data. The import checks the complete legacy row set before committing;
re-running it against the same snapshot won't duplicate events. Rehearse on an isolated database
and take the final snapshot after quiescing the old writer.

## Sources & 3rd party credits

This application benefits from these awesome projects ❤ (appearance in no special order):

- [CM Text SDK](https://github.com/cmdotcom/text-sdk-dotnet)
- [MimeKit](https://github.com/jstedfast/MimeKit)
- [SmtpServer](https://github.com/cosullivan/SmtpServer)
- [Polly](https://github.com/App-vNext/Polly#rate-limit)
- [Npgsql](https://www.npgsql.org/)
- [PostgreSQL](https://www.postgresql.org/)
- [postgres-backup-local](https://github.com/prodrigestivill/docker-postgres-backup-local)
- [Refit](https://github.com/reactiveui/refit)
- [Ardalis.SmartEnum](https://github.com/ardalis/SmartEnum)
- [Serilog.Sinks.Console](https://github.com/serilog/serilog-sinks-console)

### References

- [LUPUSEC XT1 Handbuch](https://archive.org/details/manualzilla-id-6737868/)
- [BuildX for arm64 on .Net 7.0 is broken](https://github.com/dotnet/sdk/issues/28971#issuecomment-1308881150)
- [ClickSend API - Send SMS](https://developers.clicksend.com/docs/rest/v3/?csharp#send-sms)
- [LUPUSEC_Keypad Benutzer Handbuch](https://web.archive.org/web/20240228164820/https://www.lupus-electronics.de/shop/documents/LUPUSEC_Keypad.pdf)
- [Docker .NET Runtime](https://github.com/dotnet/dotnet-docker/blob/main/README.runtime.md)
