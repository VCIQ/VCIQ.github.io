import { venturePublicFeed } from "@/lib/venture-public-feed";

// Pages exports one read-only index. The initial homepage does not embed it.
export const dynamic = "force-static";

export function GET() {
  return Response.json(venturePublicFeed());
}
