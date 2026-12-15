# Runbook: worker for the `rai_commerce_agent` queue

For the server owner. **We do not edit the server.** Until you do the steps below and set the flag, the app puts its jobs on the standard `long` queue (they still run, but share workers with other apps' long jobs: lead research, discovery). Why a separate queue: an agent turn waits on an AI provider and must not be stuck behind, or block, those jobs.

Facts used here (read on the server, 2026-12-03, read-only): Frappe reads custom queues from the `workers` key in `common_site_config.json` (`{"<queue>": {"timeout": seconds}}`; default 300 seconds). Supervisor config is `config/supervisor.conf`; a hand-added worker already exists (`frappe-bench-frappe-long-worker-b`, with a note that `bench setup supervisor` would remove it). `bench set-config` has `-g/--global` and `-p/--parse`. I could not run `supervisorctl` (it needs a password), so the status commands below are untested.

## Steps (about 5 minutes, no downtime for the website)

1. **Declare the queue and its timeout** (a turn can make up to five model calls of at most about 2 minutes each in the bad case; 600 seconds leaves room):
   ```bash
   cd /home/reckon/frappe-bench
   bench set-config -g -p workers '{"rai_commerce_agent": {"timeout": 600}}'
   ```
   If a `workers` key already exists in `sites/common_site_config.json`, merge the entry by hand instead; this command replaces the whole key.

2. **Add a worker** to `config/supervisor.conf` (copy the long-worker-b block; this is the only new block):
   ```ini
   [program:frappe-bench-frappe-rai-worker]
   command=/home/reckon/.local/bin/bench worker --queue rai_commerce_agent
   priority=4
   autostart=true
   autorestart=true
   stdout_logfile=/home/reckon/frappe-bench/logs/worker-rai.log
   stderr_logfile=/home/reckon/frappe-bench/logs/worker-rai.error.log
   user=reckon
   stopwaitsecs=660
   directory=/home/reckon/frappe-bench
   killasgroup=true
   numprocs=1
   process_name=%(program_name)s-%(process_num)d
   ```
   `stopwaitsecs` is the queue timeout plus a minute, so a restart waits for a turn in progress. Like the existing hand-added worker, this block is outside Bench's generated groups: **`bench setup supervisor` will remove it**; re-add it afterwards. Start with one worker; add a second block (`-b`) only if the owner screen shows drafts arriving late.

3. **Load it** (needs sudo):
   ```bash
   sudo supervisorctl reread && sudo supervisorctl update
   sudo supervisorctl restart frappe-bench-web: frappe-bench-frappe-schedule   # so they read the new `workers` key
   sudo supervisorctl status | grep rai
   ```
   Expect `RUNNING`. (If the group names differ, `sudo supervisorctl status` lists them.)

4. **Check that it works before switching** (the app is still on the fallback queue, so this is safe):
   ```bash
   bench --site app.reckon.tech execute rai_commerce_agent.commerce_agent_tenancy.queue_health.check
   ```
   It enqueues a heartbeat on the queue the app really uses and waits 30 seconds. While the flag is off the job goes to `long`, so this only proves a worker is alive. To prove the new worker itself, run it once as the vendor with the flag on (step 5) and look for `state: ok` and `ran_within_wait: True`.

5. **Switch the app over:**
   ```bash
   bench --site app.reckon.tech set-config rai_commerce_agent_queue_ready 1 -p
   bench --site app.reckon.tech execute rai_commerce_agent.commerce_agent_tenancy.queue_health.check
   ```
   Expected: `state: ok`, `dedicated_queue: True`, `ran_within_wait: True`. If `ran_within_wait` is `False`, switch back at once:
   ```bash
   bench --site app.reckon.tech set-config rai_commerce_agent_queue_ready 0 -p
   ```
   Jobs enqueued while the flag was on and no worker listened stay in Redis until a worker starts; they are not lost.

## Afterwards
- An hourly job (`queue_health.request_beat`) keeps a heartbeat. The owner screen's setup checklist (step 4 of the plan) shows `state` from `queue_health.status()`: `ok`, `fallback` (working, flag off), `stale` (no worker for 2 hours), `never`.
- Logs: `logs/worker-rai.log` and `logs/worker-rai.error.log`.
- Rolling back is step 5's second command; the extra worker can keep running.

## Not verified
The steps were written from Frappe's code and your current `supervisor.conf`; nothing was applied. The first real run is yours. The `workers_listening` number in the check output is only a hint (queue names carry a bench prefix); the heartbeat is the proof.
