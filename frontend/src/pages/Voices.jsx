import { VoiceBrowser } from '../ui/VoicePicker'

export default function Voices() {
  return (
    <div className="wrap page page-plain">
      <header className="page-head">
        <h1>Voices</h1>
      </header>
      <p>Press play to hear a voice. To use one, open a book and go to its Voice step.</p>
      <VoiceBrowser />
    </div>
  )
}
