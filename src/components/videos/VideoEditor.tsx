"use client";

import { useId, useState } from "react";
import { VIDEO_LANGUAGES, suppliedVideoText, videoPayload, type ManagedVideo, type VideoAudience, type VideoPayload, type VideoTranslations, type VideoRuleDraft } from "@/lib/videos";
import type en from "@/messages/videos/en.json";
import type guestbook from "@/messages/guestbook/en.json";
import VideoTextEntry from "./VideoTextEntry";
import { videoButton, videoInput } from "./VideoPagination";

export default function VideoEditor({ video, audience, locale, messages: m, editorMessages, busy, onSave, onCancel }: {
  video: ManagedVideo | null; audience: VideoAudience; locale: string; messages: typeof en;
  editorMessages: typeof guestbook.guestbook.editor; busy: boolean;
  onSave: (payload: VideoPayload) => Promise<void>; onCancel: () => void;
}) {
  const id = useId();
  const [youtube, setYoutube] = useState(video?.youtube_id ?? "");
  const [titles, setTitles] = useState<VideoTranslations>(video?.title_translations ?? {});
  const [descriptions, setDescriptions] = useState<VideoTranslations>(video?.description_translations ?? {});
  const [published, setPublished] = useState(video?.published ?? false);
  const [from, setFrom] = useState(video?.available_from ?? "");
  const [until, setUntil] = useState(video?.available_until ?? "");
  const [rules, setRules] = useState<VideoRuleDraft[]>((video?.visibility_rules ?? []).map((rule, index) => ({
    key: String(index), kind: rule.user_id !== null ? "user" : "group", target: String(rule.user_id ?? rule.group_id),
    starts_on: rule.starts_on ?? "", ends_on: rule.ends_on ?? "",
  })));
  const [invalidTitles, setInvalidTitles] = useState(false);
  function changeRule(key: string, changes: Partial<VideoRuleDraft>) {
    setRules(values => values.map(rule => rule.key === key ? { ...rule, ...changes } : rule));
  }
  const becomingPublic = Boolean(video?.visibility_rules.length && rules.length === 0);
  return <form className="space-y-5 rounded-xl border border-black/15 bg-[#f5f2eb] p-4" onSubmit={event => {
    event.preventDefault();
    const titleValues = suppliedVideoText(titles);
    if (!Object.keys(titleValues).length) { setInvalidTitles(true); document.getElementById(`${id}-de-title`)?.focus(); return; }
    if (becomingPublic && !window.confirm(m.makePublicConfirm)) return;
    void onSave(videoPayload({ youtube, titles, descriptions, published, from, until, rules }));
  }}>
    <h3 className="text-lg font-semibold">{video ? m.editVideo : m.newVideo}</h3>
    <fieldset disabled={busy} className="space-y-5">
      <label className="block space-y-1"><span>{m.youtube}</span>
        <input type="text" required value={youtube} onChange={event => setYoutube(event.target.value)} className={videoInput} />
      </label>
      <p className="text-sm text-[#68645e]">{m.languageHelp}</p>
      {invalidTitles && <p role="alert" className="text-red-700">{m.titleRequired}</p>}
      <div className="grid gap-4 lg:grid-cols-3">
        {VIDEO_LANGUAGES.map(language => <fieldset key={language} className="space-y-4 rounded-lg border border-black/10 bg-white p-3">
          <legend className="px-1 font-semibold">{m.languages[language]}</legend>
          <VideoTextEntry id={`${id}-${language}-title`} label={`${m.videoTitle} (${m.languages[language]})`} language={language}
            value={titles[language] ?? ""} limit={500} locale={locale} messages={m} editorMessages={editorMessages}
            onChange={value => { setTitles(values => ({ ...values, [language]: value })); setInvalidTitles(false); }} />
          <VideoTextEntry id={`${id}-${language}-description`} label={`${m.description} (${m.languages[language]})`} language={language}
            value={descriptions[language] ?? ""} limit={20000} multiline locale={locale} messages={m} editorMessages={editorMessages}
            onChange={value => setDescriptions(values => ({ ...values, [language]: value }))} />
        </fieldset>)}
      </div>
      <fieldset className="space-y-3 rounded-lg border border-black/15 p-3">
        <legend className="px-1 font-semibold">{m.publicationAvailability}</legend>
        <label className="flex items-center gap-2"><input type="checkbox" checked={published} onChange={event => setPublished(event.target.checked)} />{m.published}</label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm">{m.availableFrom}<input type="date" className={videoInput} value={from} onChange={event => setFrom(event.target.value)} /></label>
          <label className="space-y-1 text-sm">{m.availableUntil}<input type="date" className={videoInput} value={until} onChange={event => setUntil(event.target.value)} /></label>
        </div>
        <p className="text-xs text-[#68645e]">{m.availabilityHelp}</p>
      </fieldset>
      <fieldset className="space-y-3 rounded-lg border border-black/15 p-3">
        <legend className="px-1 font-semibold">{m.audience}</legend>
        <p className="text-sm">{m.audienceHelp}</p>
        {rules.length === 0 && <p className="font-semibold">{m.publicAudience}</p>}
        {becomingPublic && <p className="text-sm text-red-700">{m.makePublicWarning}</p>}
        {rules.map((rule, index) => <fieldset key={rule.key} className="space-y-3 rounded-lg border border-black/15 bg-white p-3">
          <legend className="px-1 text-sm font-semibold">{m.rule} {index + 1}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">{m.targetType}
              <select value={rule.kind} className={videoInput} onChange={event => changeRule(rule.key, { kind: event.target.value as VideoRuleDraft["kind"], target: "" })}>
                <option value="user">{m.user}</option><option value="group">{m.group}</option>
              </select>
            </label>
            <label className="space-y-1 text-sm">{rule.kind === "user" ? m.user : m.group}
              <select required value={rule.target} className={videoInput} onChange={event => changeRule(rule.key, { target: event.target.value })}>
                <option value="">{m.chooseTarget}</option>
                {rule.kind === "user" ? audience.users.map(user => <option key={user.id} value={user.id}>{user.username}</option>)
                  : audience.groups.map(group => <option key={group.id} value={group.id}>{group.name}</option>)}
              </select>
            </label>
            <label className="space-y-1 text-sm">{m.ruleFrom}<input type="date" className={videoInput} value={rule.starts_on} onChange={event => changeRule(rule.key, { starts_on: event.target.value })} /></label>
            <label className="space-y-1 text-sm">{m.ruleUntil}<input type="date" className={videoInput} value={rule.ends_on} onChange={event => changeRule(rule.key, { ends_on: event.target.value })} /></label>
          </div>
          <button type="button" className={videoButton} onClick={() => setRules(values => values.filter(value => value.key !== rule.key))}>{m.removeRule}</button>
        </fieldset>)}
        <p className="text-xs text-[#68645e]">{m.ruleDateHelp}</p>
        <button type="button" className={videoButton} onClick={() => setRules(values => [...values, {
          key: crypto.randomUUID(), kind: "user", target: "", starts_on: "", ends_on: "",
        }])}>{m.addRule}</button>
      </fieldset>
      <div className="flex flex-wrap gap-2"><button className={videoButton} type="submit">{m.save}</button>
        <button className={videoButton} type="button" onClick={onCancel}>{m.cancel}</button></div>
    </fieldset>
  </form>;
}
