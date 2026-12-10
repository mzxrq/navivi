import { useSyncExternalStore } from "react";
import { getUpdate, subscribeUpdate } from "../services/updater";

export const useUpdate = () => useSyncExternalStore(subscribeUpdate, getUpdate);
