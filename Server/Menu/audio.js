let audio;
const tones = { hover:[520,.04], open:[310,.095], accept:[740,.12], back:[220,.085], notice:[880,.16] };
export function sound(event, gain) {
  if (!gain || !window.AudioContext) return;
  if (!audio && !navigator.userActivation?.hasBeenActive) return;
  audio ??= new AudioContext();
  if (audio.state==='suspended') audio.resume();
  const [hz,duration] = tones[event];
  const now=audio.currentTime;
  const wave=audio.createOscillator(), volume=audio.createGain();
  wave.frequency.value=hz;
  wave.frequency.exponentialRampToValueAtTime(hz*(event==='back'?.65:1.3),now+duration);
  volume.gain.setValueAtTime(.0001,now);
  volume.gain.exponentialRampToValueAtTime(.09*gain,now+.007);
  volume.gain.exponentialRampToValueAtTime(.0001,now+duration);
  wave.connect(volume).connect(audio.destination);
  wave.start(now);
  wave.stop(now+duration);
}