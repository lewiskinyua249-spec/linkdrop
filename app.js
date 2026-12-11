const form = document.querySelector("#shorten-form");
const urlInput = document.querySelector("#url-input");
const aliasInput = document.querySelector("#alias-input");
const aliasPrefix = document.querySelector("#alias-prefix");
const message = document.querySelector("#form-message");
const list = document.querySelector("#links-list");
const count = document.querySelector("#link-count");
const submitButton = form.querySelector("button[type=submit]");

aliasPrefix.textContent = `${window.location.host}/`;

function formatDate(value) {
  const date = new Date(value);
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

function renderLinks(links) {
  count.textContent = links.length;
  if (!links.length) {
    list.innerHTML = '<div class="empty-state"><span class="empty-icon" aria-hidden="true">↗</span><p>No links yet. Your first one is just above.</p></div>';
    return;
  }

  list.replaceChildren(...links.map((link) => {
    const row = document.createElement("article");
    row.className = "link-row";

    const info = document.createElement("div");
    info.className = "link-info";

    const shortUrl = document.createElement("a");
    shortUrl.className = "short-url";
    shortUrl.href = `/${encodeURIComponent(link.code)}`;
    shortUrl.textContent = `${window.location.host}/${link.code}`;
    shortUrl.target = "_blank";
    shortUrl.rel = "noopener noreferrer";

    const destination = document.createElement("div");
    destination.className = "destination";
    destination.textContent = link.destination;
    destination.title = link.destination;

    const meta = document.createElement("div");
    meta.className = "link-meta";
    meta.textContent = `${formatDate(link.created_at)} · ${link.clicks} ${link.clicks === 1 ? "click" : "clicks"}`;

    info.append(shortUrl, destination, meta);

    const copy = document.createElement("button");
    copy.className = "copy-button";
    copy.type = "button";
    copy.textContent = "Copy link";
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(`${window.location.origin}/${link.code}`);
        copy.textContent = "Copied!";
        window.setTimeout(() => { copy.textContent = "Copy link"; }, 1400);
      } catch {
        message.textContent = "Could not copy automatically. Open the link and copy it from your address bar.";
        message.classList.remove("success");
      }
    });

    row.append(info, copy);
    return row;
  }));
}

async function loadLinks() {
  try {
    const response = await fetch("/api/links");
    if (!response.ok) throw new Error("Could not load saved links.");
    renderLinks(await response.json());
  } catch (error) {
    message.textContent = error.message;
    message.classList.remove("success");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  message.classList.remove("success");
  submitButton.disabled = true;
  submitButton.firstElementChild.textContent = "Making link...";

  try {
    const response = await fetch("/api/links", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: urlInput.value, alias: aliasInput.value }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not shorten this URL.");
    message.textContent = `Your link is ready: ${window.location.host}/${result.code}`;
    message.classList.add("success");
    urlInput.value = "";
    aliasInput.value = "";
    await loadLinks();
  } catch (error) {
    message.textContent = error.message;
    message.classList.remove("success");
  } finally {
    submitButton.disabled = false;
    submitButton.firstElementChild.textContent = "Shorten link";
  }
});

document.querySelector("#refresh-button").addEventListener("click", loadLinks);
loadLinks();
