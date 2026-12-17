import { useEffect, useState } from "react";
import { getVersion } from "@tauri-apps/api/app";
import { appConfig } from "../config/constants";

export function useAppVersion(): string {
  const [version, setVersion] = useState(appConfig.version);
  useEffect(() => {
    getVersion().then((v) => v && setVersion(v)).catch(() => {});
  }, []);
  return version;
}
