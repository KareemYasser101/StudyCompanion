import { GraduationCap } from "lucide-react";

export default function AuthLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 py-10">
      <div className="mb-8 flex flex-col items-center text-center">
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
          <GraduationCap className="h-6 w-6" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          StudyCompanion
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          AI-Powered Study Companion for EUI Students
        </p>
      </div>
      <div className="w-full max-w-md">{children}</div>
    </div>
  );
}
