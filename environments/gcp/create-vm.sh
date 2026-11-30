#!/usr/bin/env bash
# Create the disposable lab host used for every experiment in this repo.
# n2 (Intel) is required for GCE nested virtualization (/dev/kvm inside the VM),
# which Firecracker, Kata Containers and gVisor's KVM platform all need.
set -euo pipefail

: "${PROJECT:?set PROJECT to your GCP project id}"
ZONE="${ZONE:-asia-east1-b}"
NAME="${NAME:-sandbox-lab}"
MACHINE="${MACHINE:-n2-standard-8}"

gcloud compute instances create "$NAME" \
  --project="$PROJECT" --zone="$ZONE" \
  --machine-type="$MACHINE" \
  --min-cpu-platform="Intel Ice Lake" \
  --enable-nested-virtualization \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --boot-disk-size=100GB --boot-disk-type=pd-ssd \
  --labels=purpose=sandbox-lab

echo "Created $NAME. Next: gcloud compute ssh $NAME --zone $ZONE"
