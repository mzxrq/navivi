/** Two soft notes: a long export is done, and the user may be looking elsewhere. */
export function playChime() {
  try {
    const ctx = new AudioContext();
    const note = (frequency: number, start: number, seconds: number) => {
      const osc = new OscillatorNode(ctx, { frequency });
      const gain = new GainNode(ctx, { gain: 0 });
      gain.gain.setValueAtTime(0, start);
      gain.gain.linearRampToValueAtTime(0.3, start + 0.05);
      gain.gain.exponentialRampToValueAtTime(0.001, start + seconds);
      osc.connect(gain).connect(ctx.destination);
      osc.start(start);
      osc.stop(start + seconds);
      return osc;
    };
    note(523.25, ctx.currentTime, 0.4);
    note(659.25, ctx.currentTime + 0.15, 0.6).onended = () => void ctx.close();
  } catch (e) {
    console.warn("The finish sound could not be played:", e);
  }
}
