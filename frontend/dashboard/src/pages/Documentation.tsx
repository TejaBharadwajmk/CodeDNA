import { ShieldCheck, Lock, FileText } from "lucide-react";
import { PageHeader } from "../components/layout/PageHeader";

export function Documentation() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Documentation"
        description="Zero-Trust execution model, enforcement pipeline, and repository guides."
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-5">
          <ShieldCheck className="h-5 w-5 text-[#A855F7]" />
          <h2 className="mt-3 text-[15px] font-semibold text-[#FFFFFF]">
            9-Step Execution Pipeline
          </h2>
          <p className="mt-1.5 text-[12px] leading-relaxed text-[#A1A1AA]">
            Every REST, SDK, and MCP tool invocation passes through: Task Lookup &rarr; Token Validation &rarr; Revocation Check &rarr; Tool &amp; Argument Validation &rarr; Scope Check &rarr; Policy Evaluation &rarr; Single-Use Approval Gate &rarr; Execution &rarr; Redacted Audit Log.
          </p>
        </div>

        <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-5">
          <Lock className="h-5 w-5 text-[#A855F7]" />
          <h2 className="mt-3 text-[15px] font-semibold text-[#FFFFFF]">
            Scope Boundary Notice
          </h2>
          <p className="mt-1.5 text-[12px] leading-relaxed text-[#A1A1AA]">
            CodeDNA governs external tools and resources routed through its gateway. It does not intercept internal reasoning or proprietary actions inside external AI chat platforms.
          </p>
        </div>

        <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-5">
          <FileText className="h-5 w-5 text-[#A855F7]" />
          <h2 className="mt-3 text-[15px] font-semibold text-[#FFFFFF]">
            Repository Markdown Guides
          </h2>
          <ul className="mt-2 space-y-1 font-mono text-[12px] text-[#A855F7]">
            <li>docs/QUICKSTART.md</li>
            <li>docs/MCP_INTEGRATION.md</li>
            <li>docs/PYTHON_SDK.md</li>
            <li>docs/DASHBOARD.md</li>
            <li>docs/FINAL_DEMO.md</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
