import { Link } from "react-router-dom";
import { Shield, Lock, CheckSquare, ScrollText, ArrowRight, Cpu } from "lucide-react";

export function Landing() {
  return (
    <div className="min-h-screen bg-[#080808] text-[#FFFFFF]">
      <header className="border-b border-[#292929] bg-[#0D0D0D]/90">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#A855F7]/40 bg-[#A855F7]/10 text-[#A855F7]">
              <Shield className="h-4 w-4" />
            </div>
            <span className="text-[15px] font-semibold">CodeDNA</span>
          </div>
          <div className="flex items-center gap-3">
            <Link
              to="/login"
              className="rounded-lg border border-[#292929] bg-[#141414] px-3.5 py-1.5 text-[13px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
            >
              Sign in
            </Link>
            <Link
              to="/signup"
              className="rounded-lg bg-[#A855F7] px-3.5 py-1.5 text-[13px] font-semibold text-[#080808] hover:bg-[#A855F7]/90"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-16">
        <div className="max-w-3xl">
          <span className="inline-flex items-center rounded-full border border-[#A855F7]/30 bg-[#A855F7]/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-[#A855F7]">
            Zero-Trust AI Agent Security Gateway
          </span>
          <h1 className="mt-4 text-[36px] font-bold leading-tight tracking-tight sm:text-[44px]">
            Secure Every Agent. Govern Every Action.
          </h1>
          <p className="mt-4 text-[16px] leading-relaxed text-[#A1A1AA]">
            CodeDNA gives engineering teams isolated workspaces, scoped agent credentials,
            deterministic policy enforcement, human-in-the-loop approvals, and tamper-evident
            audit logs across REST, Python SDK, and MCP.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              to="/signup"
              className="inline-flex items-center gap-2 rounded-lg bg-[#A855F7] px-5 py-2.5 text-[14px] font-semibold text-[#080808] hover:bg-[#A855F7]/90"
            >
              Create Free Workspace <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-lg border border-[#292929] bg-[#141414] px-5 py-2.5 text-[14px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
            >
              Sign in to Console
            </Link>
          </div>
        </div>

        <div className="mt-16 grid grid-cols-1 gap-5 md:grid-cols-4">
          {[
            {
              icon: Lock,
              title: "Scoped Agent Identity",
              desc: "Issue hashed bearer tokens with least-privilege scopes, expiration, and instant revocation.",
            },
            {
              icon: Shield,
              title: "Default-Deny Policies",
              desc: "Evaluate DENY > REQUIRE_APPROVAL > ALLOW rules with argument-level inspection.",
            },
            {
              icon: CheckSquare,
              title: "Human Approvals",
              desc: "Pause sensitive tool calls and bind approvals to canonical SHA-256 argument hashes.",
            },
            {
              icon: Cpu,
              title: "MCP, SDK & REST",
              desc: "Connect AI agents in minutes using our official MCP server or Python SDK.",
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.title}
                className="rounded-[10px] border border-[#292929] bg-[#141414] p-5"
              >
                <Icon className="h-5 w-5 text-[#A855F7]" />
                <h2 className="mt-3 text-[15px] font-semibold text-[#FFFFFF]">{card.title}</h2>
                <p className="mt-1.5 text-[13px] text-[#A1A1AA]">{card.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-10 flex items-center gap-2 text-[12px] text-[#A1A1AA]">
          <ScrollText className="h-4 w-4 text-[#A855F7]" />
          <span>Every governed tool call is recorded in a SHA-256 hash-chained audit trail.</span>
        </div>
      </main>
    </div>
  );
}
