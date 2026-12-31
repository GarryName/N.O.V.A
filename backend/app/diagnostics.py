"""Rule-based diagnostics assistant with evidence-grounded explanations.

Produces plain-language troubleshooting suggestions from observed metrics.
No external AI is required; an optional AI layer can augment this later.
"""

from __future__ import annotations

from typing import Any


def diagnose(sample: dict[str, Any], history: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """Return a list of diagnostic findings.

    Each finding: {"severity": "info|warning|critical", "title": ..., "explanation": ..., "evidence": ..., "suggestion": ...}
    """
    findings: list[dict[str, str]] = []
    history = history or []

    cpu = sample.get("cpu_percent")
    mem = sample.get("memory_percent")
    disk = sample.get("disk_percent")
    proc_count = sample.get("process_count")
    top_procs = sample.get("top_processes", []) or []

    # CPU
    if cpu is not None:
        if cpu >= 90:
            findings.append(
                {
                    "severity": "critical",
                    "title": "CPU critically high",
                    "explanation": f"CPU usage is {cpu:.1f}%, near saturation. The system may become unresponsive.",
                    "evidence": f"cpu_percent={cpu:.1f}%",
                    "suggestion": "Identify the top CPU-consuming process and consider terminating or throttling it.",
                }
            )
        elif cpu >= 75:
            findings.append(
                {
                    "severity": "warning",
                    "title": "CPU elevated",
                    "explanation": f"CPU usage is {cpu:.1f}%, above typical idle levels.",
                    "evidence": f"cpu_percent={cpu:.1f}%",
                    "suggestion": "Check for background updates, indexing, or runaway processes.",
                }
            )

    # Memory
    if mem is not None:
        if mem >= 95:
            findings.append(
                {
                    "severity": "critical",
                    "title": "Memory critically high",
                    "explanation": f"Memory usage is {mem:.1f}%; the system may be swapping or OOM-killing processes.",
                    "evidence": f"memory_percent={mem:.1f}%",
                    "suggestion": "Close unnecessary applications or add RAM. Inspect top memory consumers below.",
                }
            )
        elif mem >= 80:
            findings.append(
                {
                    "severity": "warning",
                    "title": "Memory elevated",
                    "explanation": f"Memory usage is {mem:.1f}%, leaving little headroom.",
                    "evidence": f"memory_percent={mem:.1f}%",
                    "suggestion": "Review top memory consumers and restart memory-heavy services if safe.",
                }
            )

    # Disk
    if disk is not None:
        if disk >= 95:
            findings.append(
                {
                    "severity": "critical",
                    "title": "Disk critically full",
                    "explanation": f"Disk usage is {disk:.1f}%; writes may fail and logs may be truncated.",
                    "evidence": f"disk_percent={disk:.1f}%",
                    "suggestion": "Free space by clearing temporary files, old logs, or unused downloads.",
                }
            )
        elif disk >= 85:
            findings.append(
                {
                    "severity": "warning",
                    "title": "Disk usage high",
                    "explanation": f"Disk usage is {disk:.1f}%.",
                    "evidence": f"disk_percent={disk:.1f}%",
                    "suggestion": "Plan cleanup before the disk fills completely.",
                }
            )

    # Top process insight
    if top_procs:
        top = top_procs[0]
        pname = top.get("name", "unknown")
        pmem = top.get("memory_percent", 0)
        pcpu = top.get("cpu_percent", 0)
        if pmem > 20 or pcpu > 30:
            findings.append(
                {
                    "severity": "warning",
                    "title": f"Hot process: {pname}",
                    "explanation": f"{pname} is consuming {pcpu:.1f}% CPU and {pmem:.1f}% memory.",
                    "evidence": f"pid={top.get('pid')} cpu={pcpu:.1f}% mem={pmem:.1f}%",
                    "suggestion": "Investigate whether this process is expected. Consider restarting or updating it.",
                }
            )

    # Trend hint from history
    if len(history) >= 3:
        recent_cpu = [h.get("cpu_percent") for h in history[-3:] if h.get("cpu_percent") is not None]
        if len(recent_cpu) == 3 and all(c > 70 for c in recent_cpu):
            if recent_cpu[-1] > recent_cpu[0]:
                findings.append(
                    {
                        "severity": "warning",
                        "title": "CPU trending upward",
                        "explanation": "CPU usage has increased over the last three samples.",
                        "evidence": f"{recent_cpu[0]:.1f}% -> {recent_cpu[-1]:.1f}%",
                        "suggestion": "Monitor for a runaway process or scheduled job.",
                    }
                )

    if not findings:
        findings.append(
            {
                "severity": "info",
                "title": "System nominal",
                "explanation": "All monitored metrics are within normal ranges.",
                "evidence": f"cpu={cpu}% mem={mem}% disk={disk}%",
                "suggestion": "No action required.",
            }
        )

    return findings
