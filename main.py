import shutil
import subprocess

@app.get("/check-deno")
def check_deno():
    deno_path = shutil.which("deno")

    if not deno_path:
        return {
            "deno": False,
            "message": "Deno not found"
        }

    try:
        result = subprocess.run(
            [deno_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10
        )

        return {
            "deno": result.returncode == 0,
            "path": deno_path,
            "version": result.stdout,
            "error": result.stderr
        }

    except Exception as exc:
        return {
            "deno": False,
            "error": str(exc)
        }
