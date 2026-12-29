import { clock } from '../format'
import { usePlayer } from '../ui/player'
import { Waveform } from '../ui/Waveform'

/** The whole book as one line of sound. Each chapter is as wide as it is long. */
export function Strip({ project, narrating }) {
  const player = usePlayer()
  const chapters = project.chapters.filter((c) => c.included)
  if (!chapters.length) return null
  return (
    <ol className="strip" aria-label="The book, chapter by chapter">
      {chapters.map((chapter) => {
        const seconds = chapter.audio?.duration ?? chapter.estimate
        const current = player.chapter?.id === chapter.id
        const working = narrating && chapter.state !== 'ready' && narrating.includes(`"${chapter.title}"`)
        const state = working ? 'Narrating now' : { ready: 'Ready', outdated: 'Changed since it was narrated', none: 'Not narrated yet' }[chapter.state]
        return (
          <li key={chapter.id} style={{ flexGrow: Math.max(1, seconds) }}>
            <button
              className={`strip-chapter strip-${chapter.state} ${working ? 'strip-working' : ''} ${current ? 'strip-current' : ''}`}
              title={`${chapter.title}\n${state}, ${chapter.audio ? '' : 'about '}${clock(seconds)}`}
              aria-label={`${chapter.title}. ${state}. ${chapter.audio ? 'Play' : 'Open'}`}
              onClick={() => {
                if (chapter.audio) player.play(project, chapter.id)
                else window.location.hash = `#/book/${project.id}/manuscript/${chapter.id}`
              }}
            >
              {chapter.audio && (
                <Waveform
                  peaks={chapter.audio.peaks}
                  points={Math.max(12, Math.min(160, Math.round((seconds / project.estimate) * 260)))}
                  played={current ? player.time / chapter.audio.duration : 0}
                />
              )}
            </button>
          </li>
        )
      })}
    </ol>
  )
}
