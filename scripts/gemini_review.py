import os
import subprocess
import requests

def get_git_diff():
    base_ref = os.environ.get("GITHUB_BASE_REF", "main")
    subprocess.run(["git", "fetch", "origin", base_ref], check=True)
    result = subprocess.run(
        ["git", "diff", f"origin/{base_ref}...HEAD"],
        capture_output=True,
        text=True,
        check=True
    )
    return result.stdout

def analyze_with_gemini(diff_text):
    api_key = os.environ["GEMINI_API_KEY"]
    url = f"https://googleapis.com{api_key}"
    
    prompt = f"""You are a Senior NetDevOps Architect reviewing a Pull Request for an automated EVE-NG network lab (Ansible + NetBox).
Review the following `git diff` and provide a concise, structured audit covering:
1. **Summary of Changes**: What network configs, playbooks, or templates are modified.
2. **Syntax & Logic Check**: Any Jinja2, YAML, or Cisco/network CLI syntax errors.
3. **Security & Risk Assessment**: Any exposed credentials, overly permissive ACLs, or routing loop risks.
4. **Verdict**: Approve or Request Changes.

Git Diff:
```diff
{diff_text}
```"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }
    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]

def post_github_comment(review_body):
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    pr_number = os.environ["PR_NUMBER"]

    url = f"https://github.com{repo}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }
    payload = {
        "body": f"## 🤖 Gemini AI NetDevOps Audit\n\n{review_body}"
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    print("Successfully posted Gemini review comment to PR.")

if __name__ == "__main__":
    diff = get_git_diff()
    if not diff.strip():
        print("No code changes detected in diff.")
        exit(0)
    review = analyze_with_gemini(diff)
    post_github_comment(review)
