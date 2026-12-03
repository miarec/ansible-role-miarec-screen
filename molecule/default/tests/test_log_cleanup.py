"""Test the daily cleanup job of rotated log files.

converge.yml turns the job on. The test puts fake rotated files of several
ages next to a live log file, runs the job by hand, and checks what is left.
"""
import os
import shlex

import testinfra.utils.ansible_runner

testinfra_hosts = testinfra.utils.ansible_runner.AnsibleRunner(
    os.environ['MOLECULE_INVENTORY_FILE']).get_hosts('all')

JOB = "/etc/cron.daily/miarec-screen-rotated-logs"

# The live log files that the job serves, as the directory, the file name
# before the time of a rotation, and the file name after it.
LOG_FILES = [
    # The path that the role writes to [ErrorsLog::File].
    ("/var/log/miarec_screen/error", "errors", ".log"),
    # The trace file of miarec_screen.ini.sample, which the role doesn't change.
    ("/var/log/miarec_screen", "trace", ".log"),
]

# The job deletes files that are older than miarec_screen_log_cleanup_days, which is
# 30 by default, and compresses the files that are older than 5 minutes.
OLD = "40 days ago"
MIDDLE = "2 days ago"


def run(host, command, *args):
    """Run a command on the host, and fail the test when the command fails."""
    result = host.run(command + "".join(" " + shlex.quote(a) for a in args))
    assert result.rc == 0, f"{command} {args}: {result.stdout}{result.stderr}"
    return result.stdout


def create(host, path, age, content):
    """Create a file with a content and a modification time."""
    if path.endswith(".gz"):
        run(host, f"printf %s {shlex.quote(content)} | gzip >", path)
    else:
        run(host, f"printf %s {shlex.quote(content)} >", path)
    run(host, "touch -d", age, path)


def state(host, paths):
    """Return the inode, size, and modification time of each file that exists."""
    found = {}
    for path in paths:
        result = host.run("stat -c '%i %s %Y' " + shlex.quote(path))
        if result.rc == 0:
            found[path] = result.stdout.strip()
    return found


def test_log_cleanup_job_is_installed(host):
    job = host.file(JOB)
    assert job.is_file
    assert job.user == "root"
    assert job.mode == 0o755
    for directory, stem, extension in LOG_FILES:
        assert f"cleanup {directory} {stem} {extension}\n" in job.content_string


def test_cron_runs_the_log_cleanup_job(host):
    """cron runs, and run-parts accepts the name and the mode of the job."""
    debian = host.system_info.distribution in ("ubuntu", "debian")
    cron = host.service("cron" if debian else "crond")
    assert cron.is_running
    assert cron.is_enabled
    option = "--test" if debian else "--list"
    assert JOB in run(host, f"run-parts {option} /etc/cron.daily").splitlines()


def test_log_cleanup_job_deletes_and_compresses_rotated_files_only(host):
    created = []
    created_dirs = []
    try:
        expected_gone = []
        expected_compressed = []
        expected_untouched = []
        live_files = []
        for directory, stem, extension in LOG_FILES:
            # The controller creates the directory of a log file only when
            # it writes that log.
            missing = directory
            while not host.file(missing).exists:
                created_dirs.append(missing)
                missing = os.path.dirname(missing)
            run(host, "mkdir -p", directory)

            def path(name):
                return f"{directory}/{name}"

            def add(name, age, content="a line of the log\n"):
                create(host, path(name), age, content)
                created.append(path(name))
                return path(name)

            # The live file. When the controller hasn't written one, the test
            # creates an old one, which is the hard case: only its name
            # protects it. The controller may write to its own file at any
            # time, so the test compares only the inode of that one.
            live = path(f"{stem}{extension}")
            if host.file(live).exists:
                live_files.append(live)
            else:
                expected_untouched.append(add(f"{stem}{extension}", OLD, "the live file\n"))

            # Rotated files that are older than the days to keep.
            expected_gone.append(add(f"{stem}.20200101_000000{extension}", OLD))
            expected_gone.append(add(f"{stem}.20200102_000000{extension}.gz", OLD))
            # Rotated files that are younger than the days to keep.
            expected_compressed.append(
                add(f"{stem}.20200103_000000{extension}", MIDDLE, f"rotated {stem}\n"))
            expected_untouched.append(add(f"{stem}.20200104_000000{extension}.gz", MIDDLE))
            # A file that was rotated a moment ago.
            expected_untouched.append(add(f"{stem}.20200105_000000{extension}", "now"))
            # The name of the live file when the controller can't open the usual one.
            expected_untouched.append(
                add(f"{stem}.recover-locked.20200106_000000_1{extension}", OLD))
            # Names that only look like the name of a rotated file.
            expected_untouched.append(add(f"{stem}.2020010_000000{extension}", OLD))
            expected_untouched.append(add(f"{stem}.20200107_000000_1{extension}", OLD))
            expected_untouched.append(add(f"{stem}.20200108_000000{extension}.bak", OLD))
            expected_untouched.append(add(f"other.20200109_000000{extension}", OLD))

        compressed = [f"{p}.gz" for p in expected_compressed]
        created.extend(compressed)
        before = state(host, created + live_files)
        assert set(before) == set(created + live_files) - set(compressed)

        run(host, JOB)

        after = state(host, created + live_files)
        for p in expected_gone:
            assert p not in after, f"{p} is older than the days to keep, and still exists"
        for p in expected_compressed:
            assert p not in after, f"{p} isn't compressed"
            assert f"{p}.gz" in after, f"{p} is deleted, not compressed"
            # gzip keeps the modification time, so the days to keep count
            # from the rotation, not from the compression.
            assert after[f"{p}.gz"].split()[2] == before[p].split()[2]
            stem = os.path.basename(p).split(".")[0]
            assert run(host, "gzip -dc", f"{p}.gz") == f"rotated {stem}\n"
        for p in expected_untouched:
            assert after.get(p) == before[p], f"The job changed or deleted {p}"
        for p in live_files:
            assert p in after, f"The job deleted the live file {p}"
            assert after[p].split()[0] == before[p].split()[0], f"The job replaced {p}"

        # A second run finds nothing to do.
        run(host, JOB)
        assert state(host, created) == {p: after[p] for p in after if p in created}
    finally:
        # A job that fails the test may have compressed any of the files.
        for p in created:
            host.run("rm -f " + shlex.quote(p) + " " + shlex.quote(f"{p}.gz"))
        # The deepest directory comes first.
        for d in sorted(created_dirs, key=len, reverse=True):
            host.run("rmdir " + shlex.quote(d))
