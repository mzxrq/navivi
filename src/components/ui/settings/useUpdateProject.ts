import { useWorkspace } from "../../../hooks/useWorkspace";

/** Change a setting that is saved with the open project. */
export function useUpdateProject() {
  const { updateSettings, setIsDirty } = useWorkspace();
  return (patch: Parameters<typeof updateSettings>[0]) => {
    updateSettings(patch);
    setIsDirty(true);
  };
}
