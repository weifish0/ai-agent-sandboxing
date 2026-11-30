# Shared VM Access

Two GCE VMs are shared by the team. Both are `n2-standard-8` (8 vCPU, 32 GiB) with nested virtualization, running Ubuntu 24.04, in `asia-east1-b`.

| VM | Use for |
| --- | --- |
| `sandbox-lab` | Performance suites only, so that timing data stays clean |
| `sandbox-lab-2` | Security suites, LLM experiments, and anything exploratory |

Both have Docker 29, gVisor `runsc` (`runsc`, `runsc-kvm`), Kata 4.4 (`kata-clh`, `kata-qemu`, `kata-dragonball`), and Firecracker 1.18 installed by `environments/setup-host.sh`.

## One-time setup

1. Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install).
2. Create a dedicated configuration so that your other gcloud projects are untouched:

   ```bash
   gcloud config configurations create sandbox-lab
   gcloud auth login                      # sign in with the Google account you gave the team
   gcloud config set project project-3c0b3f3e-f09c-41ac-aff
   gcloud config set compute/zone asia-east1-b
   ```

   To switch back to your other gcloud configurations later, run `gcloud config configurations activate default`.

## Daily use

```bash
gcloud config configurations activate sandbox-lab

gcloud compute instances list                         # is it running? (STATUS)
gcloud compute instances start sandbox-lab-2          # boot (~30 s before SSH answers)
gcloud compute ssh sandbox-lab-2                      # log in (OS Login, you have sudo)

# on the VM: work in your own clone
git clone https://github.com/weifish0/ai-agent-sandboxing ~/ai-agent-sandboxing
cd ~/ai-agent-sandboxing && git switch <your-branch>
sudo docker run --rm --runtime runsc alpine uname -a  # sanity check

# when finished
who                                                   # anyone else logged in?
exit
gcloud compute instances stop sandbox-lab-2
```

Your VM username is your email with `@` and `.` replaced by `_`, for example `name_gmail_com`. Docker needs `sudo`.

Copy results back to your laptop with `gcloud compute scp --recurse sandbox-lab-2:~/ai-agent-sandboxing/results/raw/<run> ./results/raw/`. You can also commit them from the VM and push.

## Rules

- **Stop the VM when you are done.**
  - A running VM costs about NT$12 an hour.
  - A stopped VM only pays for its disk, about NT$20 a day for each VM.
  - All costs come from one teammate's credits. A budget alert notifies them at NT$1,500, NT$2,700 and NT$3,000.
- **Check `who` before stopping.** Someone else may be mid-run.
- **Keep `sandbox-lab` quiet.** Only one performance run at a time, and nothing else running alongside it. Post in the team chat before you start a perf run.
- **No secrets on disk.** Use your own Gemini key, passed inline for one command, e.g. `sudo GEMINI_API_KEY=... ./run-experiments.sh security`. Don't put it in `.bashrc`, `.env`, or the repo.
- `/root/repo` is an old non-git snapshot from the first experiment run. Don't edit it. Use your own clone.

## What your account can do

| Can | Cannot |
| --- | --- |
| List, start, and stop the VMs | Create, delete, or resize VMs |
| SSH in with sudo (OS Login) | Change project IAM, billing, or firewall |

If you need something outside this, for example a fresh VM or a bigger machine type, ask the project owner.
