"use client";

import type { ManagedVideo } from "@/lib/videos";
import type en from "@/messages/videos/en.json";
import { videoButton, videoInput } from "./VideoPagination";

export default function VideoPinControls({ video, messages: m, busy, onAction }: {
  video: ManagedVideo; messages: typeof en; busy: boolean;
  onAction: (action: string, extra?: Record<string, unknown>) => void;
}) {
  return <fieldset disabled={busy} className="space-y-3 rounded-lg border border-black/10 p-3">
    <legend className="px-1 font-semibold">{m.pinning}</legend>
    {video.pin_slot && <p className="text-sm">{m.slot} {video.pin_slot} · {m.pinExpires}: {video.pin_expires_on ?? m.noExpiry}
      {!video.is_pinned && <span> · {m.pinExpired}</span>}</p>}
    {video.published && <form className="space-y-2" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      onAction("pin", { slot: data.get("slot") ? Number(data.get("slot")) : null, expires_on: data.get("expires_on") || null });
    }}>
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1 text-sm">{m.slot}<select name="slot" className={videoInput} defaultValue={video.pin_slot ?? ""}>
          <option value="">{m.automatic}</option>{[1, 2, 3].map(slot => <option key={slot} value={slot}>{slot}</option>)}
        </select></label>
        <label className="space-y-1 text-sm">{m.pinExpires}<input type="date" name="expires_on" className={videoInput} defaultValue={video.pin_expires_on ?? ""} /></label>
        <button type="submit" className={videoButton}>{m.pin}</button>
      </div>
      <p className="text-xs text-[#68645e]">{m.pinHelp}</p>
      <p className="text-xs text-[#68645e]">{m.slotHelp}</p>
    </form>}
    {video.pin_slot && <button type="button" className={videoButton} onClick={() => onAction("unpin")}>{m.unpin}</button>}
    {!video.published && <p className="text-sm text-[#68645e]">{m.publishBeforePin}</p>}
  </fieldset>;
}
