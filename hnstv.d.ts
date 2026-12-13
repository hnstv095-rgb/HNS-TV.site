// Types for the plain JavaScript files of the Python website (hnstv-python/static/js)
declare module "*/static/js/app.js" {
  export function boot(config?: {
    mode?: "static" | "server";
    shell?: "web" | "android";
    apk?: string;
    data?: unknown;
    paid_courses?: unknown[];
    number_qr?: string;
    merchant_qr?: string;
    source?: {
      files: { path: string; content: string }[];
      binaries: { path: string; url: string }[];
    };
    icons?: Record<string, string>;
    images?: Record<string, string>;
  }): void;
}
