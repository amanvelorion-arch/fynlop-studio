import { Suspense } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { verifyAuthorizedToken } from "@/lib/auth/server";
import StudioClient from "./studio-client";

export default function StudioPage() {
  return (
    <Suspense fallback={<main className="loading-panel">Verifying private session...</main>}>
      <ProtectedStudio />
    </Suspense>
  );
}

async function ProtectedStudio() {
  const token = (await cookies()).get("fynlop_id_token")?.value;
  if (!token) redirect("/login");
  try {
    await verifyAuthorizedToken(token);
  } catch {
    redirect("/login?denied=1");
  }
  return <StudioClient />;
}
