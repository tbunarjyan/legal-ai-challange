"use client";

import { AlertTriangle, Database, Loader2 } from "lucide-react";
import { useBackend } from "@/components/backend-context";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

/**
 * The backend selector, in the header where it is visible on every page.
 *
 * The offline backend is labelled as such rather than as "fake", because what
 * matters to whoever is about to press a button is that it costs nothing and
 * returns recorded answers.
 */
export function BackendPicker() {
  const { provider, useCache, settings, setProvider, setUseCache } =
    useBackend();

  if (!settings) {
    return (
      <span className="flex items-center gap-2 text-muted-foreground text-xs">
        <Loader2 className="size-3.5 animate-spin" /> connecting
      </span>
    );
  }

  const offline = provider === settings.offline_provider;

  return (
    <TooltipProvider delayDuration={300}>
      <div className="flex items-center gap-3">
        <Tooltip>
          <TooltipTrigger asChild>
            <label className="flex cursor-pointer items-center gap-1.5 text-muted-foreground text-xs">
              <input
                type="checkbox"
                checked={useCache}
                onChange={(event) => setUseCache(event.target.checked)}
                className="size-3.5 accent-primary"
              />
              <Database className="size-3.5" />
              cache
            </label>
          </TooltipTrigger>
          <TooltipContent>
            Reuse recorded model answers where the prompt is identical. Turn off
            to force fresh calls.
          </TooltipContent>
        </Tooltip>

        <div className="flex items-center gap-2">
          <Label htmlFor="backend" className="text-muted-foreground text-xs">
            backend
          </Label>
          <Select value={provider} onValueChange={setProvider}>
            <SelectTrigger
              id="backend"
              size="sm"
              className="h-7 w-[130px] text-xs"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {settings.providers.map((name) => (
                <SelectItem key={name} value={name} className="text-xs">
                  {name === settings.offline_provider ? "offline (free)" : name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {!offline && (
          <Tooltip>
            <TooltipTrigger asChild>
              <span className="flex items-center gap-1 text-caution text-xs">
                <AlertTriangle className="size-3.5" /> live
              </span>
            </TooltipTrigger>
            <TooltipContent>
              Runs on {provider} and spends real tokens. Switch to offline to
              try the flow for free.
            </TooltipContent>
          </Tooltip>
        )}
      </div>
    </TooltipProvider>
  );
}
