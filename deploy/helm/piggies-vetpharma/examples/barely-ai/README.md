# barely-ai live wiring (preprod)

Application phases for #169 are on `main`. Live models need cluster secrets + LAN egress.

## 1. Sync score head + API keys

From a machine that can read `finsentqwen-score-head.json` and the agent Bearer keys
(never commit them):

```bash
export PREPROD_KUBECONFIG="${PREPROD_KUBECONFIG:-$HOME/.kube/k8s-ha-admin.conf}"
export SCORE_HEAD_FILE=/path/to/finsentqwen-score-head.json
export KEV_API_KEY='…'          # from barely-ai-agent /etc/kev or aictl
export FINSENTQWEN_API_KEY='…'  # from /etc/llama/secrets/llama.api-keys
./deploy/scripts/sync-barely-ai-preprod.sh
```

## 2. Optional parity check

```bash
export FINSENTQWEN_BASE_URL=http://172.16.0.105:8080
export REFERENCE_JSON=/path/to/parity-reference.json  # from PyTorch predict.py
python3 deploy/scripts/barely_ai_parity_check.py
```

## 3. Helm

Backend uses native `POST /embeddings` (not OAI `/v1/embeddings`) because lab
`--pooling none` is rejected by the OAI route.

`values.preprod.yaml` enables `barelyAi` against `172.16.0.105` once the ConfigMap/Secret
exist (`sync-barely-ai-preprod.sh` uses server-side apply for the large score-head ConfigMap).
Redeploy:

```bash
S=.agents/skills/preprod-deploy/scripts/deploy-preprod.sh
$S up --yes --image-tag <tag>
```

Confirm NetworkPolicy `piggies-vetpharma-egress-barely-ai` and smoke Insights
**Analyze View (AI)** / **Run Deep Financial Analysis**.
