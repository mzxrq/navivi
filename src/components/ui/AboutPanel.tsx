import { useEffect, useState } from "react";
import { getVersion } from "@tauri-apps/api/app";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { appConfig } from "../../config/constants";
import stockVoices from "../../../scripts/stock-voices.json";
import { MODEL_CREDITS } from "../../config/credits";
import { Check, Copy, ExternalLink } from "./icons";
import { Row, secondaryButton, Section } from "./SettingsParts";
import { call } from "../../services/backend";
import { useUpdate } from "../../hooks/useUpdate";
import { checkForUpdate, openUpdateDialog } from "../../services/updater";

const REPO = "https://github.com/mzxrq/navivi";

const open = (url: string) => call("plugin:opener|open_url", { url }).catch(console.error);

function LinkButton({ url, label }: { url: string; label: string }) {
  return (
    <button type="button" className={secondaryButton} onClick={() => open(url)}>
      <ExternalLink className="w-3.5 h-3.5" /> {label}
    </button>
  );
}

export function AboutPanel() {
  const [version, setVersion] = useState(appConfig.version);
  const [copied, setCopied] = useState(false);
  const { info, phase, error } = useUpdate();
  const latest = info?.latestVersion ?? "";
  const updateStatus = error
    ? t`Could not check for updates: ${error}`
    : !info
      ? t`Checks once a day.`
      : !info.supported
        ? t`This copy cannot update itself. Run a newer setup program instead.`
        : info.available
          ? info.notes || t`A new version is available.`
          : t`Navivi is up to date.`;

  useEffect(() => {
    getVersion().then((v) => v && setVersion(v)).catch(() => {});
  }, []);

  const details = `Navivi ${version}\n${navigator.userAgent}\n${navigator.language}`;
  const copyDetails = async () => {
    try {
      await navigator.clipboard.writeText(details);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch (error) {
      console.error(error);
    }
  };

  const credits = stockVoices.voices.filter((v) => v.verified && v.credit);

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-4 rounded-xl border border-zinc-200 dark:border-white/10 px-5 py-4">
        <img src="/navivi.svg" alt="" className="w-14 h-14 shrink-0" />
        <div className="min-w-0">
          <div className="flex items-baseline gap-2">
            <h3 className="text-[18px] font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">{appConfig.name}</h3>
            <span className="text-[12px] tabular-nums text-zinc-500 dark:text-zinc-400">{t`Version ${version}`}</span>
          </div>
          <p className="mt-1 text-[12px] leading-relaxed text-zinc-500 dark:text-zinc-400">
            <Trans>Turns waypoints and GPS tracks into narrated, cinematic map-route travel videos. Everything runs on your PC.</Trans>
          </p>
        </div>
      </div>

      <Section title={t`Updates`}>
        <Row title={`${t`Version ${version}`}`} description={updateStatus}>
          {info?.available ? (
            <button type="button" className={secondaryButton} onClick={openUpdateDialog}>
              <Trans>Update to v{latest}</Trans>
            </button>
          ) : (
            <button type="button" className={secondaryButton} disabled={phase === "checking"} onClick={() => void checkForUpdate(true)}>
              {phase === "checking" ? <Trans>Checking…</Trans> : <Trans>Check for updates</Trans>}
            </button>
          )}
        </Row>
      </Section>

      <Section title={t`Project`}>
        <Row title={t`Source code`} description={REPO.replace("https://", "")}>
          <LinkButton url={REPO} label={t`Open`} />
        </Row>
        <Row title={t`Report a problem`} description={t`Include the version and system details from "This copy" so it is easier to reproduce.`}>
          <LinkButton url={`${REPO}/issues`} label={t`Open`} />
        </Row>
        <Row title={t`This copy`} description={`${t`Version ${version}`} · ${navigator.language}`}>
          <button type="button" className={secondaryButton} onClick={copyDetails}>
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />} {copied ? t`Copied` : t`Copy details`}
          </button>
        </Row>
      </Section>

      <Section title={t`Map data`}>
        <Row title="© Mapbox, © OpenStreetMap contributors" description={t`Base maps and place names.`}>
          <LinkButton url="https://www.openstreetmap.org/copyright" label={t`Details`} />
        </Row>
        <Row title="OpenRouteService" description={t`Routes between stops, when you let the app find them.`}>
          <LinkButton url="https://openrouteservice.org" label={t`Open`} />
        </Row>
        <Row title="国土地理院 (GSI Japan)" description={t`Road and path data that drawn routes snap to in Japan.`}>
          <LinkButton url="https://maps.gsi.go.jp" label={t`Open`} />
        </Row>
      </Section>

      <Section title={t`Dictionaries`}>
        {/* EDRDG's licence asks for this sentence as written, so it stays in English. */}
        <Row
          title="JMnedict (EDRDG)"
          description={`${t`Readings of place names for the voice.`} This application uses the JMnedict dictionary file. This file is the property of the Electronic Dictionary Research and Development Group, and is used in conformance with the Group's licence (CC BY-SA 4.0).`}
        >
          <LinkButton url="https://www.edrdg.org/edrdg/licence.html" label={t`Details`} />
        </Row>
        <Row title="UniDic (unidic-lite) · MeCab" description={t`Splits the scripts into words and reads them for the voice.`}>
          <LinkButton url="https://clrd.ninjal.ac.jp/unidic/" label={t`Open`} />
        </Row>
      </Section>

      <Section title={t`Models and engines you can download`}>
        {Object.values(MODEL_CREDITS).map((m) => (
          <Row key={m.id} title={m.name} description={`${m.by} · ${m.license}`}>
            <LinkButton url={m.url} label={t`Open`} />
          </Row>
        ))}
      </Section>

      {credits.length > 0 && (
        <Section title={t`Voices that come with Navivi`}>
          {credits.map((v) => (
            <Row key={v.id} title={v.id} description={v.credit}>
              <span />
            </Row>
          ))}
        </Section>
      )}
    </div>
  );
}
