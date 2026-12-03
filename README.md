# ansible-role-miarec-screen

Ansible role for installing of MiaRec Screen Controller application.


Role Variables
--------------

- `miarec_screen_version`: The version of miarec screen files to install
- `miarec_screen_instance_name`: The instance name (default: Recorder). Multiple recorder instances could connect to the same database. Using the unique name for each instance allows to configure each instance individually.
- `miarec_screen_install_dir`: The installation directory (default: /opt/miarec_screen)
- `miarec_screen_log_dir`: The location of log files (default: /var/log/miarec_screen)
- `miarec_screen_log_cleanup_enabled`: Install a daily job that compresses and deletes rotated log files (default: false). See [Cleanup of rotated log files](#cleanup-of-rotated-log-files).
- `miarec_db_host`: The PostgreSQL host (default: 127.0.0.1)
- `miarec_db_port`: The PostgreSQL port (default: 5432)
- `miarec_db_name`: The PostgreSQL database name (default: miarecdb)
- `miarec_db_user`: The ostgreSQL database user (default: miarec)
- `miarec_db_password`: The PostgreSQL database password (default: password)
- `miarec_redis_host`: The Redis host (default: 127.0.0.1)
- `miarec_redis_port`: The Redis port (default: 6379)
- `miarec_screen_bin_user`, `miarec_screen_bin_group`: The user and group that run the service (default: root)

### TLS for PostgreSQL and Redis

MiaRec Screen Controller 2026.8.3.0 and later can connect to PostgreSQL and Redis over TLS. TLS is off by default.

The role always writes `UseSSL` from the matching `*_use_ssl` variable, so disabling TLS takes effect on the next run. The role writes the other TLS settings to `miarec_screen.ini` only when `*_use_ssl` is `true`. The role uploads a certificate file from the Ansible control machine when its `*_src` variable is set. Otherwise the file must exist on the host before the role runs. The role sets permissions only on the files it uploads. A missing parent directory is created as `0755` owned by root, and an existing directory is left alone, because it may be shared with other services. Before the release is finalized, the role checks that `miarec_screen_bin_user` can read every TLS file in use, uploaded or not, and fails the play with the file named when it cannot.

PostgreSQL variables, written to the `[Database]` section. This section covers the configuration loader, the SQL event log and the SQL errors log.

- `miarec_db_use_ssl`: Connect to PostgreSQL over TLS (default: false). Sets `UseSSL`.
- `miarec_db_tls_ca_file`: The CA certificate that validates the server certificate (default: empty). Sets `SSLCACertificates`.
- `miarec_db_tls_cert_file`: The client certificate for mutual TLS (default: empty). Sets `SSLCertificate`.
- `miarec_db_tls_key_file`: The client private key for mutual TLS (default: empty). Sets `SSLPrivateKey`.
- `miarec_db_tls_check_hostname`: Verify the server host name against its certificate (default: false). Sets `CheckHostName`.
- `miarec_db_tls_ca_file_src`, `miarec_db_tls_cert_file_src`, `miarec_db_tls_key_file_src`: Local copies of the files above (default: empty). When set, the role uploads the file to the matching path, owned by root with mode 0644 for certificates and 0640 for the key, and restarts the service when the file changed.

The application derives the libpq `sslmode`: `require` without a CA file, `verify-ca` with a CA file, and `verify-full` with a CA file and `miarec_db_tls_check_hostname: true`.

Redis variables, written to the `[RedisSubscriber]` section:

- `miarec_redis_use_ssl`: Connect to Redis over TLS (default: false). Sets `UseSSL`.
- `miarec_redis_tls_ca_file`: The CA certificate that validates the server certificate (default: empty). Sets `SSLCACertificates`.
- `miarec_redis_tls_cert_file`: The client certificate (default: empty). Sets `SSLCertificate`. Required when `miarec_redis_use_ssl` is true.
- `miarec_redis_tls_key_file`: The client private key (default: empty). Sets `SSLPrivateKey`. Required when `miarec_redis_use_ssl` is true.
- `miarec_redis_tls_check_hostname`: Verify the server host name against its certificate (default: false). Sets `CheckHostName`.
- `miarec_redis_tls_ca_file_src`, `miarec_redis_tls_cert_file_src`, `miarec_redis_tls_key_file_src`: Local copies of the files above (default: empty), see `miarec_db_tls_*_src`.

The application refuses Redis TLS without a client certificate and key, so the role fails early when `miarec_redis_use_ssl` is true and either file is not set.

The REST API reports the connection state at `http://<host>:6089/health`. The response is JSON with `status`, `database` and `redis` fields, each `ok`, `error` or `disabled`.

### TLS on the control interface

The screen recording clients connect to the controller on the TLS port of the `[Network]` section, `PortTLS`, which is 6092 in the sample configuration file. The role doesn't set the port. MiaRec Screen Controller 2026.8.3.0 and 2026.10.26.0 crash on every accepted client connection, over TCP or TLS ([ScreenRecController#15](https://github.com/miarecdev/ScreenRecController/issues/15)), so use 2026.11.15.0 or later. These variables set the TLS files of that section:

- `miarec_screen_tls_cert_file`: The path of the controller's certificate on the host (default: empty). Sets `SSLCertificate`. Set it with the key.
- `miarec_screen_tls_key_file`: The path of the controller's private key on the host (default: empty). Sets `SSLPrivateKey`. Set it with the certificate.
- `miarec_screen_tls_ca_file`: The path of a PEM file on the host with the CA certificates of the clients (default: empty). Sets `SSLCACertificates`. Set it to require client certificates.
- `miarec_screen_tls_cert_file_src`, `miarec_screen_tls_key_file_src`, `miarec_screen_tls_ca_file_src`: Local copies of the files above (default: empty), see `miarec_db_tls_*_src`.

The role writes the three file settings when any of the paths is set, and restarts the controller when a setting or an uploaded file changed. With no path set, the default, the role leaves the `[Network]` section alone. The sample configuration file then names `screen_rec_cert.pem` and `screen_rec_pkey.pem`, relative to `miarec_screen_work_dir`, and the controller creates a self-signed certificate under these names at startup when they don't exist.

The controller's certificate comes from the CA of your deployment, as the PostgreSQL and Redis client certificates do: the role doesn't create or sign certificates. Put the certificate and the key on the Ansible control machine and set `miarec_screen_tls_cert_file_src` and `miarec_screen_tls_key_file_src`, and the role uploads them as it uploads the PostgreSQL and Redis files: owner root, group `miarec_screen_bin_group`, mode 0644 for the certificate and 0640 for the key. When a file changed, the role restarts the controller, so a renewed certificate takes effect with the next run. When a `*_src` variable is empty, the file must already be on the host, and the role leaves its permissions as they are. Before the release is finalized, the role checks that `miarec_screen_bin_user` can read every file in use, uploaded or not.

Set the certificate and the key together, or neither, or the role fails. A client that verifies or pins the controller's certificate can't know a self-signed certificate before the controller starts, and that certificate changes whenever its files are lost.

When `miarec_screen_tls_ca_file` is set, the controller requires a client certificate signed by one of the CA certificates in that file, and refuses a client without one. When it's empty, the controller doesn't ask for a client certificate. If a client certificate has an extended key usage extension, it must include `clientAuth`.

The settings of the `[Network]` section that the MiaRec web portal stores in the database take precedence over `miarec_screen.ini`, which is the fallback. If the web portal sets any of these settings for a controller, the controller uses the value from the database, and the role's value has no effect.

### Cleanup of rotated log files

The controller rotates its trace log and its errors log itself, at the times that the `[Trace]` and `[ErrorsLog::File]` sections of `miarec_screen.ini` set. It renames the live file, for example `trace.log` to `trace.20261202_040000.log`, and opens a new one. It never compresses or deletes the rotated files, so they fill the disk with time.

When `miarec_screen_log_cleanup_enabled` is `true`, the role installs a daily cron job, `/etc/cron.daily/miarec-screen-rotated-logs`, that compresses the rotated files and deletes the old ones. The role also installs cron, `find`, and `gzip` when they're missing, and starts cron. When the variable is `false`, the role removes the job.

- `miarec_screen_log_cleanup_enabled`: Install the daily job (default: false). When it's false, the role removes the job.
- `miarec_screen_log_cleanup_days`: Delete the rotated files, compressed or not, that are older than this number of days (default: 30). The age is in whole days, and counts from the rotation.
- `miarec_screen_log_cleanup_compress`: Compress the rotated files with gzip (default: true). A file that was rotated less than 5 minutes ago waits for the next run.
- `miarec_screen_log_cleanup_files`: The live log files whose rotated files the job cleans up (default: the errors log and the trace file). A relative path is relative to `miarec_screen_work_dir`, as in `miarec_screen.ini`.

The cleanup is off by default, because the first run of the job on an existing installation deletes every rotated file that is older than `miarec_screen_log_cleanup_days`. Copy the files that you want to keep before you turn it on.

By default, `miarec_screen_log_cleanup_files` has two files:

- The errors log is `<miarec_screen_log_dir>/error/errors.log`, which the role writes to `miarec_screen.ini`.
- The trace file is `/var/log/miarec_screen/trace.log`, the path in `miarec_screen.ini.sample`, which the role doesn't change. The trace is off in that file.

Set `miarec_screen_log_cleanup_files` yourself when the files are somewhere else.

In the directory of each live file, the job matches only the names that the controller gives to rotated files, `<name>.<yyyyMMdd_hhmmss>.<extension>`, and the same names with `.gz`. It never touches a live file, including `<name>.recover-locked.<time>_<n>.<extension>`, which the controller writes to when it can't open the usual file.

logrotate isn't used to rotate these files, because the controller keeps the live file open and no signal makes it reopen the file. With `copytruncate`, the controller goes on writing at its old offset, so the log becomes a sparse file that grows with every rotation, and with `create`, it goes on writing to the renamed file.

Example Playbook
----------------

eg:

``` yaml
    - name: Install miarec screen recorder
      hosts: localhost
      become: yes
      roles:
        - role: ansible-role-miarec-screen
          miarec_screen_version: 1.1.0.11 
```

The above playbook will install miarec screen version 1.1.0.11.

Example with TLS for PostgreSQL and Redis:

``` yaml
    - name: Install miarec screen recorder
      hosts: screen
      become: yes
      roles:
        - role: ansible-role-miarec-screen
          miarec_screen_version: 2026.11.15.0
          miarec_screen_bin_user: miarec
          miarec_screen_bin_group: miarec
          miarec_db_use_ssl: true
          miarec_db_tls_ca_file: /etc/miarec/tls/ca.crt
          miarec_db_tls_cert_file: /etc/miarec/tls/client.crt
          miarec_db_tls_key_file: /etc/miarec/tls/client.key
          miarec_redis_use_ssl: true
          miarec_redis_tls_ca_file: /etc/miarec/tls/ca.crt
          miarec_redis_tls_cert_file: /etc/miarec/tls/client.crt
          miarec_redis_tls_key_file: /etc/miarec/tls/client.key
```

Example with TLS on the control interface, with client certificates. The role uploads the files from the control machine:

``` yaml
    - name: Install miarec screen recorder
      hosts: screen
      become: yes
      roles:
        - role: ansible-role-miarec-screen
          miarec_screen_version: 2026.11.15.0
          miarec_screen_bin_user: miarec
          miarec_screen_bin_group: miarec
          miarec_screen_tls_cert_file: /etc/miarec/tls/screen/controller.crt
          miarec_screen_tls_key_file: /etc/miarec/tls/screen/controller.key
          miarec_screen_tls_ca_file: /etc/miarec/tls/screen/ca.crt
          miarec_screen_tls_cert_file_src: files/tls/screen/controller.crt
          miarec_screen_tls_key_file_src: files/tls/screen/controller.key
          miarec_screen_tls_ca_file_src: files/tls/screen/ca.crt
```

## Testing

This role uses [Molecule](https://molecule.readthedocs.io/) with Docker for testing.
[uv](https://docs.astral.sh/uv/) is used for dependency management.

### Prerequisites

- Docker
- uv (install via `curl -LsSf https://astral.sh/uv/install.sh | sh`)

### Running Tests

```bash
# Run the default scenario
uv run molecule test

# Run the TLS scenario
uv run molecule test -s tls

# Test against a specific distro
MOLECULE_DISTRO=ubuntu2404 uv run molecule test
MOLECULE_DISTRO=rockylinux9 uv run molecule test
```

### Available Distros

| Distribution   | Variable Value  |
|----------------|-----------------|
| Ubuntu 22.04   | `ubuntu2204`    |
| Ubuntu 24.04   | `ubuntu2404`    |
| Rocky Linux 9  | `rockylinux9`   |
| RHEL 9         | `rhel9`         |

### Linting

```bash
uv run ansible-lint
```
