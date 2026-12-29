import { Choice } from '../ui/controls'

export function Rights({ book, project }) {
  return (
    <section>
      <h2>Your right to this book</h2>
      <Choice
        legend="Needed before anything is exported."
        name="rights"
        value={project.settings.rights}
        onChange={(rights) => book.changeSettings('rights', rights)}
        options={[
          { value: 'own', label: 'I wrote it, or I own the rights' },
          { value: 'public_domain', label: 'It is in the public domain', hint: 'Check this for the countries where you will publish.' },
          { value: 'licensed', label: 'I have permission to make an audiobook of it' },
        ]}
      />
    </section>
  )
}
