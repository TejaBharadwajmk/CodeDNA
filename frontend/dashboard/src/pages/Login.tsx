import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function Login() {
  const navigate = useNavigate();
  const { login, authError, isVerifyingAuth } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const ok = await login(email, password);
    if (ok) navigate("/", { replace: true });
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#080808] p-4">
      <div className="w-full max-w-md rounded-[12px] border border-[#292929] bg-[#141414] p-6 shadow-2xl">
        <div className="mb-6 space-y-3">
          <img src="/assets/codedna-logo.svg" alt="CodeDNA" className="h-8 w-auto" />
          <div>
            <h1 className="text-[20px] font-semibold text-[#FFFFFF]">Sign in to CodeDNA</h1>
            <p className="text-[12px] text-[#A1A1AA]">Secure. Govern. Control. Access your AI security workspace</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
              Work Email
            </label>
            <input
              id="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label htmlFor="login-password" className="text-[12px] font-medium text-[#A1A1AA]">
                Password
              </label>
              <Link to="/forgot-password" className="text-[11px] text-[#A855F7] hover:underline">
                Forgot password?
              </Link>
            </div>
            <input
              id="login-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
            />
          </div>

          {authError && (
            <div role="alert" className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
              {authError}
            </div>
          )}

          <button
            type="submit"
            disabled={isVerifyingAuth}
            className="flex h-9 w-full items-center justify-center rounded-lg bg-[#A855F7] text-[13px] font-semibold text-[#080808] hover:bg-[#A855F7]/90 disabled:opacity-50"
          >
            {isVerifyingAuth ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="mt-5 text-center text-[12px] text-[#A1A1AA]">
          New to CodeDNA?{" "}
          <Link to="/signup" className="font-medium text-[#A855F7] hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
