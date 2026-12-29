import { test, expect } from "@playwright/test";

test("etiquetas en el cursor, saltos de línea y texto enviado intacto", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Clave de acceso").fill("e2e-password");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  const editor = page.getByLabel("Texto para narrar");
  await editor.fill("Primera línea\nSegunda línea\n\nTercer párrafo");
  await editor.evaluate((element: HTMLTextAreaElement) => { element.focus(); element.setSelectionRange(14, 14); });
  await page.locator("summary").filter({ hasText: "Emociones y forma de hablar" }).click();
  await page.getByLabel("Buscar emoción").fill("susurrar");
  await page.getByRole("button", { name: "Susurrar (whispering)", exact: true }).click();
  const expected = "Primera línea\n(whispering) Segunda línea\n\nTercer párrafo";
  await expect(editor).toHaveValue(expected);
  await expect(editor).toBeFocused();
  const sent = page.waitForRequest(request => request.url().endsWith("/studio-api/jobs") && request.method() === "POST");
  await page.getByRole("button", { name: "Generar audio completo" }).click();
  expect((await sent).postDataJSON().text).toBe(expected);
  await expect(page.getByTestId("job-full").getByText(/^Listo/)).toBeVisible();
  await page.reload();
  await expect(editor).toHaveValue(expected);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator("summary").filter({ hasText: "Emociones y forma de hablar" }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: "test-results/emotions-mobile.png", fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: "test-results/emotions-desktop.png", fullPage: true });
  await editor.fill("x".repeat(20000));
  await page.getByRole("button", { name: "Susurrar (whispering)", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("No queda espacio");
  await expect(editor).toHaveValue("x".repeat(20000));
});

test("texto, muestra, audio completo y descarga", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Clave de acceso").fill("e2e-password");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  await page
    .getByLabel("Texto para narrar")
    .fill(
      "Hola. Esta es una prueba del estudio de voz para crear un audio descargable.",
    );
  await expect(page.getByTestId("estimate")).toContainText("s");
  await page.getByRole("button", { name: "Escuchar ejemplo" }).click();
  await expect(page.getByTestId("job-preview").getByText(/^Listo/)).toBeVisible(
    { timeout: 15000 },
  );
  await page.getByRole("button", { name: "Generar audio completo" }).click();
  const result = page.getByTestId("job-full");
  await expect(result.getByText(/^Listo/)).toBeVisible({ timeout: 15000 });
  const downloaded = page.waitForEvent("download");
  await result.getByRole("link", { name: "Descargar WAV" }).click();
  expect((await downloaded).suggestedFilename()).toMatch(/\.wav$/);
  await page.reload();
  await expect(page.getByTestId("job-full")).toBeVisible();
});

test("móvil y referencia subida", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByLabel("Clave de acceso").fill("e2e-password");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  await page.getByRole("button", { name: "Añadir voz" }).click();
  await page.getByLabel("Nombre de la voz").fill("Mi referencia");
  await page
    .getByLabel("Transcripción del audio")
    .fill("Hola, esta es mi voz de ejemplo.");
  const samples = 8000;
  const wav = Buffer.alloc(44 + samples * 2);
  wav.write("RIFF");
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(16000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(samples * 2, 40);
  await page
    .getByLabel("Audio de referencia")
    .setInputFiles({ name: "voice.wav", mimeType: "audio/wav", buffer: wav });
  await page.getByRole("button", { name: "Guardar voz" }).click();
  await expect(page.getByLabel("Voz de referencia")).toContainText(
    "Mi referencia",
  );
  await expect(
    page.getByRole("button", { name: "Generar audio completo" }),
  ).toBeDisabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("clave incorrecta y motor desconectado", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Clave de acceso").fill("incorrecta");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "La clave no es correcta",
  );
  await page.route("**/studio-api/health", (route) =>
    route.fulfill({ json: { online: false } }),
  );
  await page.getByLabel("Clave de acceso").fill("e2e-password");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  await page.getByLabel("Texto para narrar").fill("Un texto válido.");
  await expect(
    page.getByText("Motor desconectado", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Generar audio completo" }),
  ).toBeDisabled();
});

test("error de envío conserva el texto y permite reintentar", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Clave de acceso").fill("e2e-password");
  await page.getByRole("button", { name: "Entrar al estudio" }).click();
  await page
    .getByLabel("Texto para narrar")
    .fill("Este texto debe conservarse.");
  await page.route("**/studio-api/jobs", async (route) => {
    if (route.request().method() === "POST")
      await route.fulfill({
        status: 503,
        json: { detail: "Error temporal de prueba." },
      });
    else await route.continue();
  });
  await page.getByRole("button", { name: "Escuchar ejemplo" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Error temporal de prueba",
  );
  await expect(page.getByLabel("Texto para narrar")).toHaveValue(
    "Este texto debe conservarse.",
  );
  await page.unroute("**/studio-api/jobs");
  await page.getByRole("button", { name: "Escuchar ejemplo" }).click();
  await expect(page.getByTestId("job-preview").getByText(/^Listo/)).toBeVisible(
    { timeout: 15000 },
  );
});


test("biblioteca compartida permite editar y borrar desde otra sesion", async ({ page, browser }) => {
  const other = await browser.newContext();
  const friend = await other.newPage();
  try {
    for (const tab of [page, friend]) {
      await tab.goto("/");
      await tab.getByLabel("Clave de acceso").fill("e2e-password");
      await tab.getByRole("button", { name: "Entrar al estudio" }).click();
    }
    const name = `Compartida-${Date.now()}`;
    const audio = Buffer.alloc(16044);
    audio.write("RIFF"); audio.writeUInt32LE(audio.length - 8, 4);
    audio.write("WAVEfmt ", 8); audio.writeUInt32LE(16, 16);
    audio.writeUInt16LE(1, 20); audio.writeUInt16LE(1, 22);
    audio.writeUInt32LE(8000, 24); audio.writeUInt32LE(16000, 28);
    audio.writeUInt16LE(2, 32); audio.writeUInt16LE(16, 34);
    audio.write("data", 36); audio.writeUInt32LE(16000, 40);
    const result = await page.request.post("/studio-api/voices", {
      multipart: { name, text: "Una referencia", audio: { name: "voice.wav", mimeType: "audio/wav", buffer: audio } }
    });
    expect(result.status()).toBe(201);
    const voice = await result.json();
    await expect(friend.getByLabel("Voz de referencia")).toContainText(name, { timeout: 10000 });
    await friend.getByLabel("Voz de referencia").selectOption(voice.id);
    await friend.getByRole("button", { name: "Editar voz", exact: true }).click();
    await friend.getByLabel("Nombre de la voz").fill(name + " editada");
    await friend.getByLabel("Transcripci\u00f3n del audio").fill("Referencia corregida");
    await friend.getByRole("button", { name: "Guardar voz" }).click();
    await expect(friend.getByRole("heading", { name: "Editar voz compartida" })).not.toBeVisible();
    await expect(page.getByLabel("Voz de referencia")).toContainText(name + " editada", { timeout: 10000 });
    await page.reload();
    await expect(page.getByLabel("Voz de referencia")).toContainText(name + " editada");
    friend.once("dialog", dialog => dialog.accept());
    await friend.getByRole("button", { name: "Borrar voz", exact: true }).click();
    await expect(page.getByLabel("Voz de referencia")).not.toContainText(name, { timeout: 10000 });
    await friend.setViewportSize({ width: 390, height: 844 });
    expect(await friend.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  } finally { await other.close(); }
});
