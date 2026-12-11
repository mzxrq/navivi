import { DragDropContext, Draggable, Droppable } from "@hello-pangea/dnd";
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Eye, EyeOff, GripVertical, Lock } from "../../components/ui/icons";
import { Tip } from "../../components/ui/Tip";

export interface Layer { id: string; name: string; fixed?: boolean } // fixed: nothing to reorder (the compass)

const toggle = "relative group/tool size-6 shrink-0 flex items-center justify-center rounded-md hover:bg-zinc-200/70 dark:hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-navi";

/** The page's items, front first, in groups that paint over one another (banners always over sections).
 * `onMove` takes the number of steps toward the front (negative: toward the back). */
export function LayersList({ groups, selected, hidden, locked, onSelect, onHide, onLock, onMove }: {
  groups: { id: string; layers: Layer[] }[]; selected: string | null; hidden: Set<string>; locked: Set<string>;
  onSelect: (id: string) => void; onHide: (id: string) => void; onLock: (id: string) => void; onMove: (id: string, by: number) => void;
}) {
  if (!groups.some((g) => g.layers.length)) return null;
  return (
    <div>
      <p className="text-[11px] text-zinc-500 mb-1"><Trans>Layers</Trans></p>
      <DragDropContext onDragEnd={(r) => { if (r.destination) onMove(r.draggableId, r.source.index - r.destination.index); }}>
        {groups.map((group) => (
          <Droppable key={group.id} droppableId={group.id}>
            {(drop) => (
              <ul ref={drop.innerRef} {...drop.droppableProps} aria-label={t`Layers`}>
                {group.layers.map((layer, index) => (
                  <Draggable key={layer.id} draggableId={layer.id} index={index} isDragDisabled={layer.fixed}>
                    {(drag) => (
                      <li ref={drag.innerRef} {...drag.draggableProps} className={`h-8 flex items-center gap-1 pr-1 rounded-lg text-[13px] ${selected === layer.id ? "bg-navi/10 text-navi" : "text-zinc-700 dark:text-zinc-200"}`}>
                        <span {...drag.dragHandleProps} aria-label={t`Drag to reorder`} className={`w-5 flex justify-center text-zinc-400 ${layer.fixed ? "invisible" : ""}`}><GripVertical className="size-3.5" /></span>
                        <button type="button" aria-pressed={selected === layer.id} onClick={() => onSelect(layer.id)} className={`flex-1 min-w-0 h-full truncate text-left ${hidden.has(layer.id) ? "opacity-50" : ""}`}>{layer.name}</button>
                        <button type="button" className={`${toggle} ${hidden.has(layer.id) ? "" : "text-zinc-400"}`} aria-label={t`Hide on the board`} aria-pressed={hidden.has(layer.id)} onClick={() => onHide(layer.id)}>
                          {hidden.has(layer.id) ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                          <Tip label={t`Hide on the board`} align="end" />
                        </button>
                        <button type="button" className={`${toggle} ${locked.has(layer.id) ? "text-navi" : "text-zinc-300 dark:text-zinc-600"}`} aria-label={t`Lock`} aria-pressed={locked.has(layer.id)} onClick={() => onLock(layer.id)}>
                          <Lock className="size-3.5" />
                          <Tip label={t`Lock`} align="end" />
                        </button>
                      </li>
                    )}
                  </Draggable>
                ))}
                {drop.placeholder}
              </ul>
            )}
          </Droppable>
        ))}
      </DragDropContext>
    </div>
  );
}
