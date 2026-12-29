import { spawn, execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const repo = fileURLToPath(new URL("../../..", import.meta.url));
const distro = process.env.STUDIO_WSL_DISTRO || "Ubuntu-22.04";
const linuxHome =
  process.platform === "win32"
    ? execFileSync("wsl", ["-d", distro, "--exec", "sh", "-lc", 'printf %s "$HOME"'], {
        encoding: "utf8",
      }).trim()
    : "";
const python =
  process.env.STUDIO_TEST_PYTHON ||
  (process.platform === "win32"
    ? `${linuxHome}/workspace/fish-speech/.venv/bin/python`
    : "python");
const linuxRoot =
  process.platform === "win32"
    ? execFileSync("wsl", ["-d", distro, "--exec", "wslpath", "-a", repo], {
        encoding: "utf8",
      }).trim()
    : repo;
const executable = process.platform === "win32" ? "wsl" : python;
const args =
  process.platform === "win32"
    ? [
        "-d",
        distro,
        "--cd",
        linuxRoot,
        "--exec",
        python,
        "-B",
        "-m",
        "studio.tests.serve_fixture",
      ]
    : ["-B", "-m", "studio.tests.serve_fixture"];
const child = spawn(executable, args, {
  cwd: repo,
  stdio: "inherit",
  windowsHide: true,
});
child.on("error", (error) => {
  console.error(error);
  process.exitCode = 1;
});
child.on("exit", (code) => {
  process.exitCode = code || 0;
});
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => child.kill(signal));
