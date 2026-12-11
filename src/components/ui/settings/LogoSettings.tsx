import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { convertFileSrc } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { useState } from "react";
import { useWorkspace } from "../../../hooks/useWorkspace";
import { call } from "../../../services/backend";
import type { VideoLogo } from "../../../types";
import { Segmented } from "../Segmented";
import { Row, secondaryButton, Section } from "../SettingsParts";
import { Slider } from "../Slider";
import { useUpdateProject } from "./useUpdateProject";

/** The user's own picture on every frame of the exported video (settings.logo, drawn by vdoexporter). */
export function LogoSettings() {
  const { settings, metadata } = useWorkspace();
  const updateProject = useUpdateProject();
  const [failed, setFailed] = useState(false);
  const logo = settings.logo;
  const dir = metadata.directory_path;
  const change = (patch: Partial<VideoLogo>) => updateProject({ logo: { ...logo!, ...patch } });

  const choose = async () => {
    const selected = await open({ multiple: false, filters: [{ name: "PNG", extensions: ["png"] }] });
    if (typeof selected !== "string") return;
    try {
      // copied into the project, so the project keeps it when the original moves or the project is shared
      const copied = await call("copy_asset_file", { sourcePath: selected, targetDir: `${dir}/assets/image` });
      updateProject({ logo: { corner: "top-right", size: 8, ...logo, file: `assets/image/${copied.split(/[\\/]/).pop()}` } });
      setFailed(false);
    } catch (e) {
      console.error("Could not copy the logo:", e);
      setFailed(true);
    }
  };

  return (
    <Section title={t`Video logo`}>
      <Row title={t`Logo picture`} description={t`A transparent PNG drawn on every frame of the exported video.`}>
        <div className="flex items-center gap-2">
          {logo && <img src={convertFileSrc(`${dir}/${logo.file}`)} alt={logo.file.split("/").pop()} className="h-8 max-w-24 object-contain" />}
          <button type="button" className={secondaryButton} disabled={!dir} aria-describedby={dir ? undefined : "logo-needs-save"} onClick={choose}><Trans>Choose file…</Trans></button>
          {logo && <button type="button" className={secondaryButton} aria-label={t`Remove logo`} onClick={() => updateProject({ logo: undefined })}><Trans>Remove</Trans></button>}
        </div>
      </Row>
      {!dir && <p id="logo-needs-save" className="px-1 text-[12px] text-zinc-500 dark:text-zinc-400"><Trans>Save the project first.</Trans></p>}
      {failed && <p role="alert" className="px-1 text-[12px] text-red-500"><Trans>The picture could not be copied into the project.</Trans></p>}
      {logo && (
        <>
          <Row title={t`Corner`} stacked>
            <Segmented<VideoLogo["corner"]> compact label={t`Corner`} value={logo.corner} onChange={(corner) => change({ corner })} options={[
              { id: "top-left", label: t`Top left` }, { id: "top-right", label: t`Top right` },
              { id: "bottom-left", label: t`Bottom left` }, { id: "bottom-right", label: t`Bottom right` },
            ]} />
          </Row>
          <Row title={t`Size`} info={t`The logo's width, as a share of the video's width.`}>
            <div className="flex items-center gap-2">
              <Slider value={logo.size} min={3} max={25} label={t`Size`} onChange={(size) => change({ size })} className="w-36" />
              <span className="w-10 text-right text-[12px] tabular-nums text-zinc-500 dark:text-zinc-400">{logo.size}%</span>
            </div>
          </Row>
        </>
      )}
    </Section>
  );
}
