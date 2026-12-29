import { VoiceBrowser } from '../ui/VoicePicker'

export default function Voices() {
  return (
    <div className="page page-narrow">
      <header className="page-head">
        <h1>Voices</h1>
      </header>
      <p>Listen to any voice here. To use one, open a book and go to its Voices page.</p>
      <VoiceBrowser />
    </div>
  )
}
