import { useEffect, useState } from 'react'
import { api } from '../api'
import { bytes } from '../format'
import { Check, Text } from '../ui/controls'
import { Paint, Trash } from '../ui/icons'
import { useToast } from '../ui/toast'

const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches

function Editor({ scene, painting, busy, paint }) {
  const [wish, setWish] = useState(painting)
  const changed = wish.description.trim() !== painting.description
  const other = wish.title !== painting.title
  const pick = (choice) => setWish(choice)
  const go = () => {
    const chosen = [painting, ...scene.choices].find((c) => c.description === wish.description.trim())
    // Once the words are changed, Sonora can't know how many figures there should be.
    paint({ scene: { title: wish.title, chapter: wish.chapter, description: wish.description.trim(), figures: chosen?.figures ?? null } })
  }
  return (
    <div className="scene-edit">
      {scene.choices.length > 1 && (
        <fieldset>
          <legend>Scenes Sonora found in the book</legend>
          <div className="scene-choices">
            {scene.choices.map((choice) => (
              <button key={choice.title} className="button" aria-pressed={choice.title === wish.title} onClick={() => pick(choice.title === painting.title ? painting : choice)}>
                {choice.title}
              </button>
            ))}
          </div>
        </fieldset>
      )}
      <Text
        label="What is in the picture"
        hint="Change anything that isn't right, such as the colour of somebody's hair, or describe your own scene. English works best."
        multiline
        rows={7}
        maxLength={2500}
        value={wish.description}
        onChange={(description) => setWish({ ...wish, description })}
      />
      <div className="button-row">
        <button className="button button-main" disabled={busy || wish.description.trim().length < 10} onClick={go}>
          <Paint size={18} /> {other ? 'Paint this scene' : changed ? 'Paint it with my changes' : 'Paint it again'}
        </button>
        <span className="hint">The paintings you already have are kept.</span>
      </div>
    </div>
  )
}

/** The book's own animation: choose a scene, change it, paint it again. */
export default function ScenePanel({ project, jobs, start, use, onUse }) {
  const [scene, setScene] = useState(null)
  const [starting, setStarting] = useState(false)
  const notify = useToast()
  const mine = jobs.filter((job) => job.type === 'animate')
  const working = mine.some((job) => job.status === 'queued' || job.status === 'running')
  const stage = mine.map((job) => job.status).join()
  const base = `/projects/${project.id}/scene`

  useEffect(() => {
    let current = true
    api.get(base).then((data) => current && setScene(data)).catch(() => {})
    return () => {
      current = false
    }
  }, [base, stage])

  if (!scene) return null
  const { tools } = scene
  const shown = scene.paintings.find((p) => p.id === scene.shown)
  const busy = working || starting
  const space = tools.bytes * 1.15
  const cramped = !tools.ready && tools.free_bytes < space
  const act = (work) => work.then(setScene).catch((error) => notify(error.message, { error: true }))
  const paint = async (body) => {
    setStarting(true)
    if (await start('animate', { download: !tools.ready, ...body })) window.scrollTo({ top: 0, behavior: 'smooth' })
    setStarting(false)
  }

  return (
    <section className="scene">
      <h2>{shown ? 'The animation of your book' : 'Give the video its own animation'}</h2>
      {shown ? (
        <>
          <video key={shown.id} className="scene-film" src={`/api${base}/${shown.id}/preview.mp4`} poster={`/api${base}/${shown.id}/painting.png`}
            autoPlay={!still} controls={still} loop muted playsInline aria-label={`${shown.title}, moving`} />
          <div className="scene-line">
            <p><strong>{shown.title}</strong>{shown.chapter && <span>{shown.chapter}</span>}</p>
            <Check label="Use it in my video" checked={use} onChange={onUse} />
          </div>
          {scene.paintings.length > 1 && (
            <ul className="scene-paintings" aria-label="Your paintings">
              {scene.paintings.map((p) => (
                <li key={p.id}>
                  <button aria-pressed={p.id === shown.id} aria-label={`Use this painting: ${p.title}`} onClick={() => act(api.put(`${base}/${p.id}`))}>
                    <img src={`/api${base}/${p.id}/painting.png`} alt="" loading="lazy" />
                  </button>
                  {p.id !== shown.id && (
                    <button className="icon-button" aria-label={`Delete this painting: ${p.title}`} onClick={() => window.confirm('Delete this painting for good?') && act(api.delete(`${base}/${p.id}`))}>
                      <Trash size={17} />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <Editor key={shown.id} scene={scene} painting={shown} busy={busy} paint={paint} />
        </>
      ) : (
        <>
          <p>Sonora reads the book, picks a scene from it, paints it, and makes it move. It plays behind the voice for the whole video. You can change the scene and paint it again.</p>
          {!tools.possible ? (
            <p className="hint">This works in Windows only for now.</p>
          ) : (
            <>
              {!tools.ready && (
                <p>
                  The first time, Sonora downloads its painting tools: <strong>{bytes(tools.bytes)}</strong>, free, and kept on your computer for every book.
                  {cramped && <strong className="scene-cramped"> There is only {bytes(tools.free_bytes)} free on this disk. Make room for {bytes(space)} first.</strong>}
                </p>
              )}
              <div className="button-row">
                <button className="button button-main" disabled={busy || cramped} onClick={() => paint({})}>
                  <Paint size={18} /> {working ? 'Working on it' : tools.ready ? 'Make my animation' : 'Download and make my animation'}
                </button>
                <span className="hint">Without it, the video shows the cover.</span>
              </div>
            </>
          )}
        </>
      )}
    </section>
  )
}
