import { useEffect } from "react";
import shell from "../hnstv-python/templates/index.html?raw";
import data from "../hnstv-python/data/channel.json";
import hero from "../hnstv-python/static/images/hero.jpg";
import logoSvg from "../hnstv-python/static/images/logo.svg";
import numberQR from "../hnstv-python/static/images/easypaisa-number.svg?url";
import paidCourses from "../hnstv-python/data/paid-courses.json";
import { boot } from "../hnstv-python/static/js/app.js";
import appSource from "./App.tsx?raw"; // Vite glob apni file ko chhod deta hai — is liye alag se

// App icons (PNG) — file na mile tab bhi build chalti rahe (sirf install icon nahi dikhega)
const iconFiles = import.meta.glob("../hnstv-python/static/icons/*.png", {
  import: "default",
  eager: true,
}) as Record<string, string>;
const iconUrl = (name: string) => iconFiles[`../hnstv-python/static/icons/${name}`] ?? "";

/**
 * PREVIEW HARNESS
 * ---------------
 * Asal website `hnstv-python/` folder mein hai (Python Flask + HTML + CSS + JavaScript).
 * Yeh file sirf preview (aur Android app ki copy) ke liye wohi HTML template, CSS aur
 * JavaScript chalati hai — bina Python server ke.
 *
 *   npm run build                                   → website (dist/index.html)
 *   VITE_SHELL=android npx vite build --outDir …    → Android app ke andar wali copy
 */
const SHELL = import.meta.env.VITE_SHELL === "android" ? "android" : "web";

// Android app (APK) — website ke "Download" button ke liye (android-app/build_apk.sh banata hai)
const apkFiles = import.meta.glob("../hnstv-python/static/app/*.apk", {
  query: "?url",
  import: "default",
  eager: true,
}) as Record<string, string>;
const apk = SHELL === "web" ? (Object.values(apkFiles)[0] ?? "") : "";

// 💻 Source Code page (#/code) — build ke waqt har file ka text saath aata hai,
// is liye page hamesha asli, taaza code dikhata hai. Android app mein yeh shamil nahi.
const sourceText: Record<string, string> =
  SHELL === "web"
    ? (import.meta.glob(
        [
          "../hnstv-python/**/*.{py,html,css,js,java,xml,sh,bat,txt,md,svg}",
          "../hnstv-python/Procfile",
          "../hnstv-python/.gitignore",
          "!../hnstv-python/android-app/assets/**",
          "!../hnstv-python/tests/**",
          "../index.html",
          "../package.json",
          "../vite.config.ts",
          "../tsconfig.json",
          "../public/manifest.webmanifest",
          "./*.{ts,tsx}",
        ],
        { query: "?raw", import: "default", eager: true },
      ) as Record<string, string>)
    : {};

const sourceImages: Record<string, string> =
  SHELL === "web"
    ? (import.meta.glob(["../hnstv-python/static/**/*.{png,jpg}", "../hnstv-python/android-app/res/**/*.png"], {
        import: "default",
        eager: true,
      }) as Record<string, string>)
    : {};

const toPath = (key: string) =>
  key.startsWith("../") ? key.slice(3) : key.startsWith("./") ? `src/${key.slice(2)}` : key;

function sourceFiles() {
  if (SHELL !== "web") return undefined;
  const files = Object.entries(sourceText).map(([key, content]) => ({ path: toPath(key), content }));
  files.push({ path: "src/App.tsx", content: appSource });
  files.push({ path: "hnstv-python/data/channel.json", content: JSON.stringify(data, null, 1) });
  files.push({ path: "hnstv-python/data/paid-courses.json", content: JSON.stringify(paidCourses, null, 2) });
  const binaries = Object.entries({ ...sourceImages, ...apkFiles }).map(([key, url]) => ({ path: toPath(key), url }));
  return { files, binaries };
}

const logo = data.channel.avatar || logoSvg;

const body = (shell.match(/<body[^>]*>([\s\S]*?)<\/body>/i)?.[1] ?? "")
  .replace(/<script[\s\S]*?<\/script>/gi, "")
  .replace(/\{\{\s*logo_url\s*\}\}/g, logo)
  .replace(/\{\{\s*url_for\(\s*'static'\s*,\s*filename\s*=\s*'([^']+)'\s*\)\s*\}\}/g, (_m, file: string) =>
    file.endsWith("hero.jpg") ? hero : `/static/${file}`,
  )
  .replace(/\{\{[\s\S]*?\}\}/g, "");

export default function App() {
  useEffect(() => {
    boot({
      mode: "static",
      shell: SHELL,
      apk,
      data,
      paid_courses: paidCourses,
      number_qr: numberQR,
      source: sourceFiles(),
      icons: { icon192: iconUrl("icon-192.png"), icon512: iconUrl("icon-512.png"), apple: iconUrl("apple-touch-icon.png") },
      images: { logo, banner: data.channel.banner || hero, hero },
    });
  }, []);

  return <div dangerouslySetInnerHTML={{ __html: body }} />;
}
