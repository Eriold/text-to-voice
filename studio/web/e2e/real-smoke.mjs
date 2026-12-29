// Opt-in hardware test. Run with: pnpm exec node e2e/real-smoke.mjs
import { chromium } from "@playwright/test";
import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";

const data = path.resolve("../.data");
const expectedProfile = process.env.STUDIO_EXPECT_PROFILE;
const evidence = path.join(data, expectedProfile === "background" ? "verification-background" : "verification");
await mkdir(evidence, { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1100 },
  acceptDownloads: true,
});
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const report = {
  started: new Date().toISOString(),
  jobs: [],
  browserErrors: errors,
};
try {
  await page.goto("http://127.0.0.1:8090");
  await page.screenshot({
    path: path.join(evidence, "login.png"),
    fullPage: true,
  });
  await page
    .getByLabel("Clave de acceso")
    .fill((await readFile(path.join(data, "access-code.txt"), "utf8")).trim());
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  if (expectedProfile === "background") {
    await page.getByText("Segundo plano experimental", { exact: true }).waitFor();
  }
  await page.getByLabel("Voz de referencia").selectOption("local:neutra");
  const text =
    "Hola. Esta es una prueba real del estudio de voz. Podemos escuchar una muestra antes de generar la narración completa y descargar el resultado para compartir nuestras historias con otras personas de forma sencilla.";
  await page.getByLabel("Texto para narrar").fill(text);
  await page.screenshot({
    path: path.join(evidence, "studio-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(evidence, "studio-mobile.png"),
    fullPage: true,
  });
  if (
    !(await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ))
  )
    throw new Error("Mobile overflow");
  await page.setViewportSize({ width: 1440, height: 1100 });
  for (const kind of ["preview", "full"]) {
    const start = Date.now();
    const responsePromise = page.waitForResponse(
      (r) =>
        r.url().endsWith("/studio-api/jobs") && r.request().method() === "POST",
    );
    await page
      .getByRole("button", {
        name:
          kind === "preview" ? "Escuchar ejemplo" : "Generar audio completo",
      })
      .click();
    const response = await responsePromise;
    if (response.status() !== 202) throw new Error(await response.text());
    const created = await response.json();
    let job;
    for (let i = 0; i < 300; i++) {
      job = await (
        await context.request.get(
          `http://127.0.0.1:8090/studio-api/jobs/${created.id}`,
        )
      ).json();
      if (["done", "error", "cancelled"].includes(job.status)) break;
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
    if (job.status !== "done") throw new Error(JSON.stringify(job));
    if (expectedProfile && job.engine_profile !== expectedProfile) throw new Error("Unexpected engine profile");
    if (!(job.generation_seconds > 0)) throw new Error("Missing generation timing");
    const card = page
      .getByTestId(`job-${kind}`)
      .filter({ has: page.locator(`a[href*="${created.id}"]`) });
    await card
      .getByRole("link", { name: "Descargar WAV" })
      .waitFor({ timeout: 10000 });
    const downloadPromise = page.waitForEvent("download");
    await card.getByRole("link", { name: "Descargar WAV" }).click();
    await (await downloadPromise).saveAs(path.join(evidence, `${kind}.wav`));
    const audio = card.locator("audio");
    await audio.evaluate(async (node) => {
      node.muted = true;
      await node.play();
    });
    report.jobs.push({
      id: job.id,
      kind,
      status: job.status,
      seconds: job.duration,
      chunks: job.total,
      previewContentSeconds: job.preview_content_seconds,
      elapsedSeconds: (Date.now() - start) / 1000,
      generationSeconds: job.generation_seconds,
      engineProfile: job.engine_profile,
    });
    console.log(JSON.stringify(report.jobs.at(-1)));
  }
  await page.screenshot({
    path: path.join(evidence, "studio-completed.png"),
    fullPage: true,
  });
  await page.reload();
  await page.getByTestId("job-full").first().waitFor();
  if (errors.length) throw new Error(errors.join("\n"));
  report.finished = new Date().toISOString();
  await writeFile(
    path.join(evidence, "real-smoke.json"),
    JSON.stringify(report, null, 2),
  );
  console.log(
    "PASS: real preview + full audio, downloads, playback, reload, desktop/mobile, no JS errors",
  );
} finally {
  await browser.close();
}
