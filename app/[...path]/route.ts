import { NextResponse } from "next/server";
import { AI_APPLICATIONS } from "@/lib/apps";

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

export async function GET(_request: Request, context: RouteContext) {
  const { path } = await context.params;
  const application = AI_APPLICATIONS.find((item) => {
    const routeSlug = new URL(item.route).pathname.split("/")[1];
    return item.id === path[0] || routeSlug === path[0];
  });
  if (!application) {
    return NextResponse.redirect(new URL("/", "https://studio.fynlop.com"), 307);
  }

  const studioUrl = new URL(application.route);
  const suffix = path.slice(1).join("/");
  if (suffix) studioUrl.pathname = `${studioUrl.pathname}${suffix}`;
  return NextResponse.redirect(studioUrl, 307);
}
