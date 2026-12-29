import { ventureDirectory } from "@/lib/venture-directory";

// Pages exports one read-only index. The initial homepage does not embed it.
export const dynamic = "force-static";

export function GET() {
  return Response.json(ventureDirectory());
}
