import {
  Database,
  Monitor,
  RefreshCw,
  Server,
} from "lucide-react";

import type { LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { useSystemHealth } from "@/hooks/useSystemHealth";

type Status = "online" | "offline" | "checking" | "unknown";

interface StatusRowProps {
  title: string;
  description: string;
  icon: LucideIcon;
  status: Status;
}

const statusConfig = {
  online: {
    label: "Online",
    dot: "bg-green-500",
    text: "text-green-600",
  },
  offline: {
    label: "Unavailable",
    dot: "bg-red-500",
    text: "text-red-600",
  },
  checking: {
    label: "Checking",
    dot: "bg-amber-500 animate-pulse",
    text: "text-amber-600",
  },
  unknown: {
    label: "Unknown",
    dot: "bg-slate-400",
    text: "text-slate-500",
  },
};

function StatusRow({
  title,
  description,
  icon: Icon,
  status,
}: StatusRowProps) {
  const config = statusConfig[status];

  return (
    <div className="flex items-center justify-between gap-3 py-4">
      <div className="flex items-center gap-3">
        <div className="rounded-lg bg-slate-100 p-3">
          <Icon className="h-5 w-5 text-[#163653]" />
        </div>

        <div>
          <p className="text-sm font-medium">{title}</p>
          <p className="text-xs text-muted-foreground">
            {description}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <span
          className={`h-2 w-2 rounded-full ${config.dot}`}
        />
        <span className={`text-xs font-medium ${config.text}`}>
          {config.label}
        </span>
      </div>
    </div>
  );
}

export default function SystemStatus() {
  const { apiHealth, databaseHealth } = useSystemHealth();

  const apiStatus: Status = apiHealth.isError
    ? "offline"
    : apiHealth.isSuccess
      ? "online"
      : apiHealth.isFetching
        ? "checking"
        : "unknown";

  const databaseStatus: Status =
    apiStatus !== "online"
      ? "unknown"
      : databaseHealth.isError
        ? "offline"
        : databaseHealth.isSuccess
          ? "online"
          : databaseHealth.isFetching
            ? "checking"
            : "unknown";

  const isRefreshing =
    apiHealth.isFetching || databaseHealth.isFetching;

  async function handleRefresh() {
    const result = await apiHealth.refetch();

    if (result.isSuccess) {
      await databaseHealth.refetch();
    }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle>System Status</CardTitle>
            <CardDescription>
              Monitor application connectivity
            </CardDescription>
          </div>

          <Button
            variant="ghost"
            size="icon"
            onClick={handleRefresh}
            disabled={isRefreshing}
            aria-label="Refresh system status"
          >
            <RefreshCw
              className={`h-4 w-4 ${
                isRefreshing ? "animate-spin" : ""
              }`}
            />
          </Button>
        </div>
      </CardHeader>

      <CardContent>
        <div className="divide-y">
          <StatusRow
            title="Frontend Application"
            description="React + TypeScript"
            icon={Monitor}
            status="online"
          />

          <StatusRow
            title="Backend API"
            description={
              apiHealth.data
                ? `FastAPI · v${apiHealth.data.version}`
                : "FastAPI"
            }
            icon={Server}
            status={apiStatus}
          />

          <StatusRow
            title="Database Connection"
            description="PostgreSQL"
            icon={Database}
            status={databaseStatus}
          />
        </div>

        <p className="mt-4 text-xs text-muted-foreground">
          Automatically refreshed every 30 seconds
        </p>
      </CardContent>
    </Card>
  );
}