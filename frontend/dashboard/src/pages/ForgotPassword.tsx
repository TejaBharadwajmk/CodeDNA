import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Shield } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { requestPasswordReset } from "../services/auth";

export function ForgotPassword() {
  const { baseUrl } = useAuth();
  const [email, setEmail] = useState("");
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await requestPasswordReset(baseUrl, email);
      setSubmittedMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request reset");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#080808] p-4">
      <div className="w-full max-w-md rounded-[12px] border border-[#292929] bg-[#141414] p-6 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-[#A855F7]/40 bg-[#A855F7]/10 text-[#A855F7]">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-[20px] font-semibold text-[#FFFFFF]">Reset Password</h1>
            <p className="text-[12px] text-[#A1A1AA]">Receive a single-use expiring reset link</p>
          </div>
        </div>

        {submittedMsg ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-[#22C55E]/40 bg-[#22C55E]/10 p-3 text-[13px] text-[#22C55E]">
              {submittedMsg}
            </div>
            <Link to="/login" className="block text-center text-[13px] font-medium text-[#A855F7] hover:underline">
              Back to Sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="reset-email" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Account Email
              </label>
              <input
                id="reset-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              />
            </div>

            {error && (
              <div role="alert" className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="flex h-9 w-full items-center justify-center rounded-lg bg-[#A855F7] text-[13px] font-semibold text-[#080808] hover:bg-[#A855F7]/90"
            >
              Send Reset Link
            </button>
            <Link to="/login" className="block text-center text-[12px] text-[#A1A1AA] hover:text-[#A855F7]">
              Back to Sign in
            </Link>
          </form>
        )}
      </div>
    </div>
  );
}
