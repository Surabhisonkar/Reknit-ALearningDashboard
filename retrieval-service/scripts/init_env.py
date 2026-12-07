"""Create .env from .env.example with freshly generated secrets (never overwrites)."""

import secrets
import stat

from _common import SERVICE_DIR

target = SERVICE_DIR / ".env"
if target.exists():
    raise SystemExit(f"{target} already exists; leaving it untouched.")

lines = []
for line in (SERVICE_DIR / ".env.example").read_text().splitlines():
    if line.startswith(("POSTGRES_PASSWORD=", "SERVICE_API_KEY=")):
        line = line.split("=", 1)[0] + "=" + secrets.token_hex(24)  # 48 chars, letters+digits
    lines.append(line)
target.write_text("\n".join(lines) + "\n")
target.chmod(stat.S_IRUSR | stat.S_IWUSR)
print(f"Wrote {target} with generated secrets. Review EMBEDDING_DIM before first start.")
