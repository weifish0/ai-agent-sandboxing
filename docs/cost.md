# Cloud cost

Both lab VMs (`sandbox-lab`, `sandbox-lab-2`; see [`vm-access.md`](vm-access.md)) ran on one teammate's new-account
GCP free-trial credit. Figures were read from the GCP billing console on 2026-12-08 for the period 2026-11-01 to
2026-12-07; the console's daily chart shows no spend before 2026-11-29. Amounts are in NT$.

| Item | NT$ |
| --- | ---: |
| Compute Engine | 1,883.48 |
| Networking | 7.89 |
| **Total spent** | **1,891.37** |
| Free-trial credit (total) | 9,534.00 |
| Credit remaining (as shown by the console) | 7,646.73 |

Spent / credit ≈ 19.8 %. The console's remaining figure differs from `9,534.00 − 1,891.37` by NT$4.10, most likely
because recent usage had not yet been applied to the credit balance; we report both numbers as shown. The console marks the last days of the period (2026-12-05 to 12-07) as partly
estimated.

Source screenshot: [`slides/assets/gcp-billing.png`](../slides/assets/gcp-billing.png) (cropped at the right edge).

How the VMs were created: `environments/gcp/create-vm.sh` (`n2-standard-8`, `--enable-nested-virtualization`,
Ubuntu 24.04, 100 GB pd-ssd, `asia-east1-b`), then `environments/setup-host.sh` to install every runtime.
