// Builds the project site from the markdown that already lives at the
// repository root. Nothing is written by hand for the site: the pages listed
// in PAGES are copied into _content/ with their links rewritten, then rendered.
//
// THE BOUNDARY: this build reads exactly the files named in PAGES, by name,
// from the repository root, and nothing else outside site/ (the sitemap asks
// git only for the dates of those same files). It never globs the
// repository and never reads private/ or output/, which hold one person's
// search. Add a page only by naming a tracked public file here.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { generateSitemap, sitePathFor } from "./scripts/sitemap.cjs";

const SITE = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(SITE, "..");
const REPOSITORY = "https://github.com/xanderyzwich/ai-job-search-kit";
const BRANCH = "main";
const LINKS = {
  repository: REPOSITORY,
  branch: BRANCH,
  home: "https://coreydmccarty.dev/",
  // The main site's theme tokens, loaded over this site's own copy of them.
  theme: process.env.SITE_THEME_URL || "https://coreydmccarty.dev/css/theme.css",
};
const PATH_PREFIX = process.env.SITE_PATH_PREFIX || "/ai-job-search-kit/";

// Repository file -> address on the site, in navigation order. Root-level
// public files only; a path containing a slash is refused below.
const PAGES = {
  "README.md": { url: "/", nav: "home" },
  "QUICKSTART.md": { url: "/quickstart/", nav: "quickstart" },
  "ARCHITECTURE.md": { url: "/architecture/", nav: "architecture" },
  "CHANGELOG.md": { url: "/changelog/", nav: "changelog" },
  "TERMS_AND_PRIVACY.md": { url: "/terms/", nav: "terms" },
};
for (const source of Object.keys(PAGES)) {
  if (source.includes("/") || source.includes("\\")) {
    throw new Error(`PAGES may only name root-level files, not ${source}`);
  }
}

function siteUrl(url) {
  return PATH_PREFIX.replace(/\/$/, "") + url;
}

// Point a relative markdown link at the matching site page, or at the file
// on GitHub when it is not part of the site.
function rewriteLinks(markdown, source) {
  return markdown.replace(/\]\(([^)\s]+)\)/g, (whole, target) => {
    if (/^([a-z]+:|#|\/)/i.test(target)) return whole;
    const [file, anchor] = target.split("#");
    const resolved = path.posix.normalize(
      path.posix.join(path.posix.dirname(source), file),
    );
    const page = PAGES[resolved];
    const address = page
      ? siteUrl(page.url)
      : `${REPOSITORY}/blob/${BRANCH}/${resolved}`;
    return `](${address}${anchor ? "#" + anchor : ""})`;
  });
}

// The date of the newest changelog entry, so the header never states it twice.
function lastChange() {
  const changelog = fs.readFileSync(path.join(REPO_ROOT, "CHANGELOG.md"), "utf8");
  const match = changelog.match(/^## (\d{4}-\d{2}-\d{2})/m);
  return match ? match[1] : "";
}

// An id for a changelog entry, from its heading text: the date and the first
// words of the title. The headings never change once written, so neither do
// the ids, and a link to an entry keeps working.
function entryId(text, used) {
  const plain = text
    .replace(/<[^>]+>/g, "")
    .replace(/&[a-z#0-9]+;/gi, " ")
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  let id = plain.length > 64 ? plain.slice(0, 64).replace(/-[^-]*$/, "") : plain;
  let n = 2;
  while (used.has(id)) id = `${plain.slice(0, 60)}-${n++}`;
  used.add(id);
  return id;
}

// The changelog is long, so each entry is folded: its heading stays visible
// and its body opens on a click. Done on the rendered HTML, so the inline code
// in titles is already rendered. The newest entry starts open.
function foldChangelog(html) {
  const used = new Set();
  const parts = html.split(/(?=<h2[ >])/);
  const intro = parts.shift();
  const entries = parts.map((part, index) => {
    const match = part.match(/^<h2[^>]*>([\s\S]*?)<\/h2>([\s\S]*)$/);
    if (!match) return part;
    const [, heading, body] = match;
    const id = entryId(heading, used);
    return (
      `<details class="entry" id="${id}"${index === 0 ? " open" : ""}>` +
      `<summary><h2>${heading}</h2></summary>` +
      `<div class="entry-body">${body}` +
      `<p class="entry-link"><a href="#${id}">link to this entry</a></p></div></details>\n`
    );
  });
  return intro + entries.join("");
}

// Tailwind reads the layout for the classes in use and writes one stylesheet.
function buildStyles() {
  execFileSync(
    "npx",
    ["@tailwindcss/cli", "-i", "styles/site.css", "-o", "_site/assets/site.css", "--minify"],
    { cwd: SITE, stdio: ["ignore", "ignore", "inherit"] },
  );
}

// Written once a production build has finished, to _site/sitemap.xml, which
// the main site's sitemap index names. Sources are the real files at the
// repository root, not the generated copies in _content/ (those are not
// tracked by git, so their dates would be the time of the build). The
// utility in scripts/ is shared with two other sites and kept byte-identical:
// its source is scripts/sitemap.cjs in the owner's main-site repository, so a
// change is made there and copied here, never made here first.
function writeSitemap({ dir, results, runMode, outputMode }) {
  if (runMode !== "build" || outputMode !== "fs") return;
  const sources = new Map(
    Object.entries(PAGES).map(([source, page]) => [page.url, source]),
  );
  const sitemap = generateSitemap({
    baseUrl: LINKS.home,
    outputDir: dir.output,
    pathPrefix: PATH_PREFIX,
    pages: results.map(({ outputPath }) => {
      const source = sources.get(sitePathFor(outputPath, dir.output));
      return { outputPath, source: source && path.join(REPO_ROOT, source) };
    }),
  });
  console.log(`[sitemap] ${sitemap.count} pages, ${sitemap.withLastmod} with a last-modified date`);
}

function prepareContent() {
  const content = path.join(SITE, "_content");
  fs.rmSync(content, { recursive: true, force: true });
  fs.mkdirSync(content);
  for (const [source, page] of Object.entries(PAGES)) {
    const markdown = fs.readFileSync(path.join(REPO_ROOT, source), "utf8");
    const heading = markdown.match(/^# (.+)$/m);
    const frontMatter = [
      "---",
      `title: ${JSON.stringify(heading ? heading[1] : "AI Job Search Kit")}`,
      `permalink: ${JSON.stringify(page.url)}`,
      "layout: page.njk",
      `source: ${JSON.stringify(source)}`,
      "---",
      "",
    ].join("\n");
    fs.writeFileSync(
      path.join(content, source),
      frontMatter + rewriteLinks(markdown, source),
    );
  }
}

export default function (eleventyConfig) {
  prepareContent();
  eleventyConfig.on("eleventy.after", buildStyles);
  eleventyConfig.on("eleventy.after", writeSitemap);
  eleventyConfig.addWatchTarget("./styles/");
  eleventyConfig.addGlobalData("links", LINKS);
  eleventyConfig.addGlobalData("lastChange", lastChange());
  eleventyConfig.addGlobalData(
    "navigation",
    Object.values(PAGES).filter((page) => page.nav),
  );
  eleventyConfig.addFilter("foldChangelog", foldChangelog);
  // _content is generated and gitignored, but must still be read.
  eleventyConfig.setUseGitIgnore(false);
  eleventyConfig.ignores.add("node_modules/**");
  return {
    dir: { input: "_content", includes: "../_includes", output: "_site" },
    pathPrefix: PATH_PREFIX,
    templateFormats: ["md"],
    // The docs contain shell, YAML and braces, never template syntax.
    markdownTemplateEngine: false,
  };
}
