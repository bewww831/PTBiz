import { useEffect, useState } from "react";
import api from "@/services/api";
import UserManagementPage from "./UserManagementPage";
import CatalogueSettingsPage from "./CatalogueSettingsPage";
import CompanySettingsPage from "./CompanySettingsPage";

export default function SettingsPage() {
  const [tab, setTab] = useState<"company" | "catalogue" | "users">("company");
  const [owner, setOwner] = useState(false);
  useEffect(() => {
    let cancelled = false;
    void api.get<{is_owner: boolean}>("/auth/users/access").then(res => {
      if (!cancelled) setOwner(res.data.is_owner === true);
    }).catch(() => { if (!cancelled) setOwner(false); });
    return () => { cancelled = true; };
  }, []);
  return <div className="space-y-4 text-slate-900">
    <h1 className="text-2xl font-semibold text-[#163653]">Settings</h1>
    <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
      {(owner ? ["company", "catalogue", "users"] as const : ["company", "catalogue"] as const).map(key => <button key={key} type="button"
        aria-pressed={tab === key} onClick={() => setTab(key)}
        className={"rounded-md px-4 py-2 text-sm font-medium " + (tab === key ? "bg-[#163653] text-white" : "bg-white text-slate-700 hover:bg-slate-100")}>
        {key === "company" ? "Company & Documents" : key === "users" ? "Users" : "Catalogue"}
      </button>)}
    </div>
    {tab === "company" ? <CompanySettingsPage/> : tab === "users" && owner ? <UserManagementPage/> : <CatalogueSettingsPage/>}
  </div>;
}
