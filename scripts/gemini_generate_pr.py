import os
import json
import subprocess
import time
import yaml
import requests

GEMINI_HOST = "generativelanguage." + "googleapis.com"
GITHUB_API_HOST = "api." + "github.com"

def fetch_netbox_context():
    nb_url = os.environ.get("NETBOX_URL", "http://192.168.75.129").rstrip("/")
    nb_token = os.environ.get("NETBOX_TOKEN", "").strip()
    if not nb_token:
        return "NetBox token not provided."
    headers = {"Authorization": f"Token {nb_token}", "Accept": "application/json"}
    try:
        resp = requests.get(f"{nb_url}/api/dcim/devices/?limit=50", headers=headers, timeout=15)
        resp.raise_for_status()
        devices = []
        for d in resp.json().get("results", []):
            devices.append({
                "name": d.get("name"),
                "role": (d.get("role") or {}).get("name"),
                "platform": (d.get("platform") or {}).get("slug"),
                "primary_ip": (d.get("primary_ip4") or {}).get("address"),
                "site": (d.get("site") or {}).get("name"),
            })
        return json.dumps(devices, indent=2)
    except Exception as e:
        return f"Failed to query NetBox: {e}"

def get_candidate_models(api_key):
    url = f"https://{GEMINI_HOST}/v1beta/models?key={api_key}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    models = resp.json().get("models", [])
    valid = [
        m["name"] for m in models
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and ("gemini" in m["name"] or "gemma" in m["name"])
        and all(x not in m["name"] for x in ["live", "tts", "image", "embedding", "aqa", "vision"])
    ]
    priority_order = ["flash-lite", "flash", "gemini-3", "gemini-2.5", "gemini-2.0", "gemma"]
    ordered = []
    for p in priority_order:
        for m in reversed(valid):
            if p in m and m not in ordered:
                ordered.append(m)
    for m in reversed(valid):
        if m not in ordered:
            ordered.append(m)
    return ordered

def generate_files_with_gemini(user_prompt, netbox_json):
    api_key = os.environ["GEMINI_API_KEY"].strip()
    candidates = get_candidate_models(api_key)

    system_instruction = f"""You are a Senior NetDevOps Automation Engineer.
Known EVE-NG management IPs: DGW_01=192.168.100.101, SRT_02=192.168.100.150 (always use these IPs and cisco.iosxr.iosxr).

STRICT YAML & CISCO IOS-XR RULES (FOLLOW EVERY RULE):
1. Generate ONLY 3 files:
   - `ansible/inventory.yml`
   - `ansible/templates/l3vpn_iosxr.j2`
   - `ansible/deploy_l3vpn.yml`
2. Put ALL Cisco IOS-XR CLI commands (`vrf`, `route-policy`, `router bgp`) ONLY inside `ansible/templates/l3vpn_iosxr.j2`. NEVER put multi-line strings or CLI commands inside `.yml` files.
3. In `ansible/deploy_l3vpn.yml`, use `iosxr_config:` with `src: templates/l3vpn_iosxr.j2` and `commit_comment: "Automated L3VPN deployment via GitOps"`.
4. In `ansible/inventory.yml`, define `DGW_01` and `SRT_02` using their exact `primary_ip` (without `/mask`) from NetBox, `ansible_network_os: iosxr`, `ansible_connection: network_cli`, `ansible_user: hoangpv`, `ansible_password: "{{{{ lookup('env', 'ROUTER_PASSWORD') }}}}"`, plus simple scalar vars (`loopback_ip`, `peer_ip`, `bgp_as`, `vrf_name`, `rd`, `rt`, `allowed_prefix`).

Live NetBox Inventory:
{netbox_json}

User Request:
{user_prompt}

Respond ONLY with a valid JSON object using this exact schema (no markdown fences):
{{
  "branch_name": "ai-gen/short-kebab-case-name",
  "pr_title": "Short descriptive Pull Request title",
  "pr_summary": "Markdown summary of the generated network configuration and routing policy",
  "files": [
    {{
      "path": "ansible/inventory.yml",
      "content": "..."
    }},
    {{
      "path": "ansible/templates/l3vpn_iosxr.j2",
      "content": "..."
    }},
    {{
      "path": "ansible/deploy_l3vpn.yml",
      "content": "..."
    }}
  ]
}}"""

    payload = {
        "contents": [{"parts": [{"text": system_instruction}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }

    last_err = None
    for model_name in candidates:
        print(f"Trying model: {model_name} ...")
        url = f"https://{GEMINI_HOST}/v1beta/{model_name}:generateContent?key={api_key}"
        resp = requests.post(url, json=payload, timeout=60)
        if resp.status_code == 200:
            try:
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                plan = json.loads(raw_text)
                for fobj in plan["files"]:
                    if fobj["path"].endswith((".yml", ".yaml")):
                        yaml.safe_load(fobj["content"])
                print(f"Success & valid YAML generated with model: {model_name}")
                return plan
            except Exception as parse_err:
                print(f"Invalid YAML/JSON from {model_name}: {parse_err}")
                last_err = str(parse_err)
                continue
        elif resp.status_code in (429, 404, 400, 500, 502, 503, 504):
            print(f"Skipping {model_name} (HTTP {resp.status_code})")
            last_err = f"{model_name}: HTTP {resp.status_code}"
            continue
        else:
            resp.raise_for_status()
    raise RuntimeError(f"All models failed. Last error: {last_err}")

def git_commit_and_push(plan):
    branch = f"{plan['branch_name']}-{int(time.time())}"
    subprocess.run(["git", "config", "user.name", "Gemini-NetDevOps-Bot"], check=True)
    subprocess.run(["git", "config", "user.email", "gemini-bot@https://github.com"], check=True)
    subprocess.run(["git", "checkout", "-b", branch], check=True)

    for file_obj in plan["files"]:
        file_path = file_obj["path"]
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "w") as f:
            f.write(file_obj["content"])
        print(f"Generated: {file_path}")

    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-m", plan["pr_title"]], check=True)
    subprocess.run(["git", "push", "-u", "origin", branch], check=True)
    return branch

def open_pull_request(branch, plan):
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    url = f"https://{GITHUB_API_HOST}/repos/{repo}/pulls"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }
    payload = {
        "title": f"🤖 [AI-Generated] {plan['pr_title']}",
        "head": branch,
        "base": "main",
        "body": f"### Automated Configuration Generated by Gemini AI (Grounded in NetBox)\n\n{plan['pr_summary']}"
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    print(f"Pull Request created: {resp.json()['html_url']}")

if __name__ == "__main__":
    prompt = os.environ["USER_REQUEST"]
    nb_data = fetch_netbox_context()
    print("NetBox Context:", nb_data)
    plan = generate_files_with_gemini(prompt, nb_data)
    branch = git_commit_and_push(plan)
    open_pull_request(branch, plan)
