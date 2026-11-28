import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function CanvasPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Connect Canvas LMS</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Import your EUI courses, lecture slides, and upcoming deadlines automatically.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Canvas Integration (Coming in Phase P5)</CardTitle>
          <CardDescription>
            Canvas personal access token setup and automatic course import will be enabled in
            Phase P5. You can skip this step now and explore the workspace or add courses manually.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Once enabled, you will paste your Canvas token here to sync courses, PDF/PPTX materials,
          and assignment deadlines.
        </CardContent>
        <CardFooter className="flex justify-end">
          <Link href="/dashboard">
            <Button variant="outline">Skip for now</Button>
          </Link>
        </CardFooter>
      </Card>
    </div>
  );
}
