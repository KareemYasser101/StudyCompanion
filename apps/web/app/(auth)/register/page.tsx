"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, authApi } from "@/lib/api";

interface FieldErrors {
  full_name?: string;
  email?: string;
  password?: string;
  password_confirm?: string;
}

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [isDuplicateEmail, setIsDuplicateEmail] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  function validateLocally(): FieldErrors {
    const errors: FieldErrors = {};
    if (!fullName.trim()) {
      errors.full_name = "Full name is required.";
    }
    if (!email.trim() || !email.includes("@")) {
      errors.email = "Enter a valid EUI email address.";
    }
    if (
      password.length < 8 ||
      !/[A-Z]/.test(password) ||
      !/[a-z]/.test(password) ||
      !/[0-9]/.test(password)
    ) {
      errors.password =
        "Password must be at least 8 characters and include an uppercase letter, a lowercase letter, and a digit.";
    }
    if (passwordConfirm !== password) {
      errors.password_confirm = "Password confirmation does not match.";
    }
    return errors;
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setServerError(null);
    setIsDuplicateEmail(false);

    const localErrors = validateLocally();
    setFieldErrors(localErrors);
    if (Object.keys(localErrors).length > 0) {
      return;
    }

    setSubmitting(true);
    try {
      await authApi.register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        password_confirm: passwordConfirm,
      });
      router.replace("/canvas");
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.detail);
        if (err.status === 409) {
          setIsDuplicateEmail(true);
        }
      } else {
        setServerError("Unable to create account right now. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create Account</CardTitle>
        <CardDescription>
          Register with your EUI student email to get started.
        </CardDescription>
      </CardHeader>
      <form onSubmit={handleSubmit} noValidate>
        <CardContent className="space-y-4">
          {serverError ? (
            <Alert variant="destructive">
              <span>{serverError}</span>
              {isDuplicateEmail ? (
                <>
                  {" "}
                  <Link href="/login" className="font-semibold underline">
                    Log In instead
                  </Link>
                </>
              ) : null}
            </Alert>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="full_name">Full Name</Label>
            <Input
              id="full_name"
              name="full_name"
              type="text"
              autoComplete="name"
              placeholder="e.g. Kareem Yasser"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              aria-invalid={Boolean(fieldErrors.full_name)}
              required
            />
            {fieldErrors.full_name ? (
              <p className="text-xs text-destructive">{fieldErrors.full_name}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="email">EUI Email</Label>
            <Input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              placeholder="22-101100@students.eui.edu.eg"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={Boolean(fieldErrors.email)}
              required
            />
            {fieldErrors.email ? (
              <p className="text-xs text-destructive">{fieldErrors.email}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              name="password"
              type="password"
              autoComplete="new-password"
              placeholder="At least 8 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={Boolean(fieldErrors.password)}
              required
            />
            {fieldErrors.password ? (
              <p className="text-xs text-destructive">{fieldErrors.password}</p>
            ) : (
              <p className="text-xs text-muted-foreground">
                Minimum 8 characters with uppercase, lowercase, and a number.
              </p>
            )}
          </div>

          <div className="space-y-2">
            <Label htmlFor="password_confirm">Confirm Password</Label>
            <Input
              id="password_confirm"
              name="password_confirm"
              type="password"
              autoComplete="new-password"
              placeholder="Re-enter your password"
              value={passwordConfirm}
              onChange={(e) => setPasswordConfirm(e.target.value)}
              aria-invalid={Boolean(fieldErrors.password_confirm)}
              required
            />
            {fieldErrors.password_confirm ? (
              <p className="text-xs text-destructive">{fieldErrors.password_confirm}</p>
            ) : null}
          </div>
        </CardContent>
        <CardFooter className="flex flex-col space-y-4">
          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Creating account..." : "Register"}
          </Button>
          <p className="text-center text-sm text-muted-foreground">
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-primary hover:underline">
              Log In
            </Link>
          </p>
        </CardFooter>
      </form>
    </Card>
  );
}
