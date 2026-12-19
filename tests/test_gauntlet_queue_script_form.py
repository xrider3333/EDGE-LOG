import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_script_form_imports_job_host():
    # `python tools/gauntlet_queue.py --help` must not die on `from tools.job_host`.
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "gauntlet_queue.py"), "--help"],
                       cwd=os.path.join(REPO, "tools"), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "--on-desktop" in r.stdout


def test_repo_is_the_checkout_this_pcs_runner_reads():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gq_here", os.path.join(REPO, "tools", "gauntlet_queue.py"))
    gq = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gq)
    razer, desktop = gq.REPOS
    assert gq.pick_repo(isdir=lambda p: True) == razer                        # the Razer is unchanged
    assert gq.pick_repo(isdir=lambda p: p.startswith(desktop)) == desktop
    assert gq.pick_repo(isdir=lambda p: False) == razer                       # neither: the old refusal text
