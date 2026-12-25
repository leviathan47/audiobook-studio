import { useEffect, useRef, useState } from "react";

import {
  AudioLines,
  Search,
  Menu,
  X,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
  Plus,
  Headphones,
  BookOpen,
  Sparkles,
  Upload,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ArrowUpRight,
  Library,
} from "lucide-react";

import { AnimatePresence, motion } from "framer-motion";

import "./App.css";

const API = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");\nconst DONATE_URL = import.meta.env.VITE_DONATE_URL || "";

const sampleBooks = [
  {
    title: "The Great Gatsby",
    author: "F. Scott Fitzgerald",
    genre: "Classic Literature",
    theme: "gatsby",
    description:
      "Behind the glittering parties and extravagant mansions lies a story of longing, obsession and a dream that refuses to die.",
    progress: 68,
  },
  {
    title: "1984",
    author: "George Orwell",
    genre: "Dystopian Fiction",
    theme: "1984",
    description:
      "A chilling vision of a world where truth is controlled and freedom is only an illusion.",
    progress: 32,
  },
  {
    title: "The Art of War",
    author: "Sun Tzu",
    genre: "Philosophy",
    theme: "war",
    description:
      "Ancient wisdom on strategy, conflict and the art of understanding your opponent.",
    progress: 85,
  },
  {
    title: "Frankenstein",
    author: "Mary Shelley",
    genre: "Gothic Fiction",
    theme: "frankenstein",
    description:
      "A creator, his creation and the terrible consequences of ambition.",
    progress: 12,
  },
];

const featureSlides = [
  {
    title: "The Great Gatsby",
    author: "F. Scott Fitzgerald",
    label: "A LITERARY CLASSIC",
    description:
      "A story of ambition, obsession and the pursuit of an impossible dream.",
    theme: "gatsby",
  },
  {
    title: "1984",
    author: "George Orwell",
    label: "A WORLD REIMAGINED",
    description:
      "In a world where every move is watched, freedom becomes the greatest rebellion.",
    theme: "1984",
  },
  {
    title: "Frankenstein",
    author: "Mary Shelley",
    label: "THE GOTHIC COLLECTION",
    description:
      "What happens when the desire to create becomes greater than the wisdom to understand?",
    theme: "frankenstein",
  },
];

function formatTime(seconds) {
  if (!Number.isFinite(seconds)) return "00:00";

  const minutes = Math.floor(seconds / 60);
  const remaining = Math.floor(seconds % 60);

  return `${String(minutes).padStart(2, "0")}:${String(
    remaining
  ).padStart(2, "0")}`;
}

function App() {
  const [page, setPage] = useState("Home");
  const [menuOpen, setMenuOpen] = useState(false);

  const [books, setBooks] = useState([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [search, setSearch] = useState("");

  const [slide, setSlide] = useState(0);

  const [selectedFile, setSelectedFile] = useState(null);
  const [voice, setVoice] = useState("en-US-AriaNeural");

  const [generating, setGenerating] = useState(false);
const [generationMessage, setGenerationMessage] = useState("");
const [generationError, setGenerationError] = useState("");

const [generationProgress, setGenerationProgress] = useState(0);
const [generationChapters, setGenerationChapters] = useState([]);
const [generationAudiobookId, setGenerationAudiobookId] = useState(null);

  const [currentBook, setCurrentBook] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.8);
  const [playerOpen, setPlayerOpen] = useState(false);
  const [playerChapters, setPlayerChapters] = useState([]);
  const [chaptersLoading, setChaptersLoading] = useState(false);
  const [pendingSeek, setPendingSeek] = useState(0);

  const fileInputRef = useRef(null);
  const audioRef = useRef(null);

  const allBooks = [...books, ...sampleBooks];

  const filteredBooks = allBooks.filter((book) =>
    book.title.toLowerCase().includes(search.toLowerCase())
  );

  const currentFeature = featureSlides[slide];

  // Retrieve generated audiobooks.
  useEffect(() => {
    async function loadLibrary() {
      try {
        const response = await fetch(`${API}/api/audiobooks`);

        if (!response.ok) return;

        const data = await response.json();

        const loadedBooks = data
          .filter((item) => item.audio_url)
          .map((item, index) => ({
            id: item.id || item.audio_url,
            title: item.title || "Untitled audiobook",
            author: "Created with Sonora",
            genre: "Your audiobook",
            theme: ["gatsby", "1984", "war", "frankenstein"][
              index % 4
            ],
            progress: 0,
            audioUrl: item.audio_url.startsWith("http")
              ? item.audio_url
              : new URL(item.audio_url, API).toString(),
          }));

        setBooks(loadedBooks);
      } catch (error) {
        console.error("Could not load library:", error);
      }
    }

    loadLibrary();
  }, []);

  // Keep audio volume synchronized.
  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.volume = volume;
    }
  }, [volume]);

  // Synchronize player when the selected book changes.
  useEffect(() => {
    if (!currentBook?.audioUrl || !audioRef.current) return;

    audioRef.current.load();

    if (playing) {
      audioRef.current.play().catch((error) => {
        console.error("Playback error:", error);
        setPlaying(false);
      });
    }
  }, [currentBook]);

  function navigate(destination) {
    setPage(destination);
    setMenuOpen(false);
    setSearchOpen(false);
  }

  async function selectBook(book) {
    if (!book.audioUrl) {
      alert(
        "This is a sample title. Generate an audiobook to listen to it."
      );
      return;
    }

    if (currentBook?.id === book.id) {
      setPlayerOpen(true);
      togglePlayback();
      return;
    }

    setCurrentBook(book);
    setCurrentTime(0);
    setDuration(0);
    setPlaying(true);
    setPlayerOpen(true);
    setPlayerChapters([]);
    setChaptersLoading(true);

    try {
      const response = await fetch(`${API}/api/audiobooks/${book.id}/chapters`);
      if (!response.ok) {
        throw new Error("Could not load the chapter list.");
      }
      const chapters = await response.json();
      setPlayerChapters(chapters);

      // Resume the last saved chapter and position on this browser.
      try {
        const saved = JSON.parse(localStorage.getItem(`sonora-progress-${book.id}`) || "null");
        if (saved && Number.isFinite(saved.time) && saved.time > 0) {
          const savedChapter = chapters.find(
            (chapter) => chapter.index === saved.chapterIndex && chapter.status === "completed"
          );
          if (savedChapter) {
            setPendingSeek(saved.time);
            playChapter({ ...savedChapter, resumeTime: saved.time });
          } else if (!saved.chapterIndex) {
            if (audioRef.current?.readyState >= 1) {
              const safeSeek = Math.min(saved.time, audioRef.current.duration || saved.time);
              audioRef.current.currentTime = safeSeek;
              setCurrentTime(safeSeek);
            } else {
              setPendingSeek(saved.time);
            }
          }
        }
      } catch (error) {
        console.warn("Could not restore listening progress:", error);
      }
    } catch (error) {
      console.error("Could not load chapters:", error);
    } finally {
      setChaptersLoading(false);
    }
  }

  function playChapter(chapter) {
    if (chapter.status !== "completed" || !chapter.audio_url || !currentBook) return;

    const audioUrl = chapter.audio_url.startsWith("http")
      ? chapter.audio_url
      : new URL(chapter.audio_url, API).toString();

    setCurrentBook({
      ...currentBook,
      audioUrl,
      activeChapterIndex: chapter.index,
    });
    setCurrentTime(chapter.resumeTime || 0);
    setPendingSeek(chapter.resumeTime || 0);
    setDuration(0);
    setPlaying(true);
  }

  function handleChapterEnded() {
    if (!currentBook?.activeChapterIndex) {
      setPlaying(false);
      return;
    }

    const nextChapter = playerChapters.find(
      (chapter) =>
        chapter.index > currentBook.activeChapterIndex &&
        chapter.status === "completed" &&
        chapter.audio_url
    );

    if (nextChapter) {
      playChapter(nextChapter);
    } else {
      setPlaying(false);
    }
  }

  function handleAudioTimeUpdate() {
    if (!audioRef.current || !currentBook?.id) return;

    const time = audioRef.current.currentTime;
    setCurrentTime(time);

    try {
      localStorage.setItem(
        `sonora-progress-${currentBook.id}`,
        JSON.stringify({
          time,
          chapterIndex: currentBook.activeChapterIndex || null,
          updatedAt: Date.now(),
        })
      );
    } catch (error) {
      console.warn("Could not save listening progress:", error);
    }
  }

  function togglePlayback() {
    if (!audioRef.current || !currentBook?.audioUrl) return;

    if (playing) {
      audioRef.current.pause();
    } else {
      audioRef.current.play().catch(console.error);
    }
  }

  async function generateAudiobook() {
  if (!selectedFile) {
    setGenerationError("Please select a book first.");
    return;
  }

  setGenerating(true);
  setGenerationError("");
  setGenerationMessage("Uploading your manuscript...");
  setGenerationProgress(0);
  setGenerationChapters([]);
  setGenerationAudiobookId(null);

  const formData = new FormData();
  formData.append("file", selectedFile);
  formData.append("voice", voice);

  try {
    // Step 1: Upload the book
    const response = await fetch(`${API}/api/generate`, {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Could not upload your book.");
    }

    if (!data.id) {
      throw new Error("The server did not return an audiobook ID.");
    }

    setGenerationAudiobookId(data.id);

    setGenerationMessage("Book uploaded. Preparing chapters...");

    // Step 2: Monitor audio generation
    let latestProgress = null;

    for (let attempt = 0; attempt < 2400; attempt++) {
      const progressResponse = await fetch(
        `${API}/api/audiobooks/${data.id}/progress`
      );

      const progressData = await progressResponse.json();

      if (!progressResponse.ok) {
        throw new Error(
          progressData.detail || "Could not check generation progress."
        );
      }

      latestProgress = progressData;

      setGenerationProgress(
        Number(progressData.progress_percent) || 0
      );

      setGenerationChapters(progressData.chapters || []);

      if (
        progressData.status === "completed" ||
        progressData.status === "completed_with_errors" ||
        progressData.status === "failed" ||
        progressData.status === "interrupted"
      ) {
        break;
      }

      if (progressData.current_chapter) {
        setGenerationMessage(
          `Creating audio: ${progressData.current_chapter}`
        );
      } else {
        setGenerationMessage(
          `Generating your audiobook... ${progressData.progress_percent || 0}%`
        );
      }

      await new Promise((resolve) => setTimeout(resolve, 1500));
    }

    if (!latestProgress) {
      throw new Error("Could not retrieve generation results.");
    }

    if (
      latestProgress.status !== "completed" &&
      latestProgress.status !== "completed_with_errors"
    ) {
      throw new Error(
        latestProgress.error ||
        "Audiobook generation did not finish successfully."
      );
    }

    // Step 3: Find successfully generated chapters
    const completedChapters = (latestProgress.chapters || []).filter(
      (chapter) =>
        chapter.status === "completed" && chapter.audio_url
    );

    if (completedChapters.length === 0) {
      throw new Error("No audio chapters were successfully generated.");
    }

    setGenerationMessage("Finalising your audiobook...");

    // Step 4: Try to combine the chapters into one MP3
    let audioPath = completedChapters[0].audio_url;

    try {
      const mergeResponse = await fetch(
        `${API}/api/audiobooks/${data.id}/merge`,
        { method: "POST" }
      );

      const mergeData = await mergeResponse.json();

      if (mergeResponse.ok && mergeData.audio_url) {
        audioPath = mergeData.audio_url;
      }
    } catch (mergeError) {
      console.warn("Could not merge chapters:", mergeError);
    }

    // Step 5: Add the finished audiobook to the library
    const newBook = {
      id: data.id,
      title: data.title || selectedFile.name,
      author: "Created with Sonora",
      genre: "Your audiobook",
      theme: "gatsby",
      progress: 0,
      audioUrl: audioPath.startsWith("http")
        ? audioPath
        : `${API}${audioPath}`,
      chapters: latestProgress.chapters || [],
    };

    setBooks((previousBooks) => [
      newBook,
      ...previousBooks.filter((book) => book.id !== newBook.id),
    ]);

    setCurrentBook(newBook);
    setCurrentTime(0);
    setPlaying(false);
    setPlayerOpen(true);

    setSelectedFile(null);
    setGenerationProgress(100);

    if (latestProgress.status === "completed_with_errors") {
      setGenerationMessage(
        "Audiobook ready, but some chapters could not be generated."
      );
    } else {
      setGenerationMessage("Your audiobook is ready!");
    }

    setPage("Library");

  } catch (error) {
    console.error("Audiobook generation failed:", error);
    setGenerationError(error.message || "Something went wrong.");
    setGenerationMessage("");

  } finally {
    setGenerating(false);
  }
}

  function nextSlide() {
    setSlide((previous) => (previous + 1) % featureSlides.length);
  }

  function previousSlide() {
    setSlide(
      (previous) =>
        (previous - 1 + featureSlides.length) %
        featureSlides.length
    );
  }

  function seekAudio(event) {
    if (!audioRef.current) return;

    const value = Number(event.target.value);

    audioRef.current.currentTime = value;
    setCurrentTime(value);
  }

  return (
    <div className="sonora-app">

      {/* AUDIO ENGINE */}

      <audio
        ref={audioRef}
        src={currentBook?.audioUrl || ""}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={handleChapterEnded}
        onTimeUpdate={handleAudioTimeUpdate}
        onLoadedMetadata={() => {
          if (audioRef.current) {
            setDuration(audioRef.current.duration);
            if (pendingSeek > 0) {
              const safeSeek = Math.min(pendingSeek, audioRef.current.duration || pendingSeek);
              audioRef.current.currentTime = safeSeek;
              setCurrentTime(safeSeek);
              setPendingSeek(0);
            }
          }
        }}
      />

      {/* NAVIGATION */}

      <header className="site-header">

        <button
          className="brand"
          onClick={() => navigate("Home")}
        >
          <AudioLines size={23} />
          <span>sonora<span className="brand-dot">.</span></span>
        </button>

        <nav className={`desktop-navigation ${menuOpen ? "mobile-visible" : ""}`}>

          {["Home", "Library", "Discover", "Studio"].map(
            (item) => (
              <button
                key={item}
                className={page === item ? "nav-active" : ""}
                onClick={() =>
                  navigate(
                    item === "Studio" ? "Create Audiobook" : item
                  )
                }
              >
                {item}
              </button>
            )
          )}

        </nav>

        <div className="header-actions">

          <button
            className="header-icon"
            onClick={() => setSearchOpen((previous) => !previous)}
            aria-label="Search"
          >
            <Search size={18} />
          </button>

          <button
            className="header-icon mobile-menu-button"
            onClick={() => setMenuOpen((previous) => !previous)}
          >
            {menuOpen ? <X size={21} /> : <Menu size={21} />}
          </button>

          <button
            className="profile-button"
            onClick={() => navigate("Settings")}
          >
            L
          </button>

        </div>

        <AnimatePresence>
          {searchOpen && (
            <motion.div
              className="search-panel"
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
            >
              <Search size={18} />
              <input
                autoFocus
                placeholder="Search books..."
                value={search}
                onChange={(event) =>
                  setSearch(event.target.value)
                }
              />
              <button onClick={() => setSearchOpen(false)}>
                <X size={17} />
              </button>
            </motion.div>
          )}
        </AnimatePresence>

      </header>

      {/* HOME PAGE */}

      {page === "Home" && (
        <motion.main
          className="home-page"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >

          {/* CINEMATIC FEATURE */}

          <section className={`cinematic-hero hero-${currentFeature.theme}`}>

            <div className="hero-image-overlay"></div>

            <div className="hero-grain"></div>

            <div className="hero-information">

              <div className="hero-label">
                <span></span>
                {currentFeature.label}
              </div>

              <div className="hero-series">
                THE SONORA COLLECTION
              </div>

              <AnimatePresence mode="wait">

                <motion.div
                  key={slide}
                  initial={{ opacity: 0, y: 14 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.45 }}
                >

                  <h1>{currentFeature.title}</h1>

                  <h2>
                    Written by {currentFeature.author}
                  </h2>

                  <p>{currentFeature.description}</p>

                </motion.div>

              </AnimatePresence>

              <div className="hero-buttons">

                <button
                  className="hero-listen-button"
                  onClick={() => {
                    const book = allBooks.find(
                      (item) =>
                        item.title === currentFeature.title
                    );

                    if (book) selectBook(book);
                  }}
                >
                  <Play size={15} fill="currentColor" />
                  Listen now
                </button>

                <button
                  className="hero-library-button"
                  onClick={() => navigate("Library")}
                >
                  Explore book
                  <ArrowUpRight size={16} />
                </button>

              </div>

            </div>

            <div className="hero-book-display">

              <div className={`hero-book-cover cover-${currentFeature.theme}`}>

                <div className="hero-cover-top">
                  A SONORA EDITION
                </div>

                <div className="hero-cover-title">
                  {currentFeature.title}
                </div>

                <div className="hero-cover-author">
                  {currentFeature.author}
                </div>

              </div>

            </div>

            <div className="hero-footer">

              <div>
                <span>EXPERIENCE</span>
                <strong>Literature, reimagined.</strong>
              </div>

              <div>
                <span>COLLECTION</span>
                <strong>Stories worth remembering.</strong>
              </div>

              <div className="hero-pagination">
                <button onClick={previousSlide}>
                  <ChevronLeft size={18} />
                </button>

                <span>
                  0{slide + 1} / 0{featureSlides.length}
                </span>

                <button onClick={nextSlide}>
                  <ChevronRight size={18} />
                </button>
              </div>

            </div>

          </section>

          {/* INTRODUCTION */}

          <section className="editorial-intro">

            <div>
              <span>WELCOME TO SONORA</span>

              <h2>
                A different way
                <br />
                to experience <em>stories.</em>
              </h2>
            </div>

            <p>
              Some stories are too good to stay on the page.
              Discover a growing world of audiobooks, or give
              your own books a voice.
            </p>

          </section>

          {/* CONTINUE LISTENING */}

          <section className="content-section">

            <div className="section-heading">

              <div>
                <span>BACK TO WHERE YOU LEFT OFF</span>
                <h2>Continue listening</h2>
              </div>

              <button onClick={() => navigate("Library")}>
                Your library <ArrowUpRight size={15} />
              </button>

            </div>

            <div className="continue-row">

              {sampleBooks.slice(0, 3).map((book) => (
                <button
                  className="continue-item"
                  key={book.title}
                  onClick={() => selectBook(book)}
                >

                  <div className={`continue-art art-${book.theme}`}>
                    <BookOpen size={25} />
                  </div>

                  <div className="continue-info">

                    <h3>{book.title}</h3>

                    <p>{book.author}</p>

                    <div className="continue-progress">
                      <span
                        style={{ width: `${book.progress}%` }}
                      />
                    </div>

                  </div>

                  <Play size={17} />

                </button>
              ))}

            </div>

          </section>

          {/* BOOK COLLECTION */}

          <section className="content-section">

            <div className="section-heading">

              <div>
                <span>HANDPICKED FOR YOUR WORLD</span>
                <h2>Stories to get lost in</h2>
              </div>

              <button onClick={() => navigate("Library")}>
                Explore collection <ArrowUpRight size={15} />
              </button>

            </div>

            <div className="editorial-book-grid">

              {filteredBooks.slice(0, 4).map((book, index) => (
                <BookArtwork
                  key={book.id || book.title}
                  book={book}
                  index={index}
                  onPlay={selectBook}
                />
              ))}

            </div>

          </section>

          {/* STUDIO FEATURE */}

          <section className="studio-feature">

            <div className="studio-feature-image">
              <div className="studio-orbit">
                <AudioLines size={70} />
              </div>
            </div>

            <div className="studio-feature-text">

              <span>YOUR WORDS. YOUR WORLD.</span>

              <h2>
                Turn the page.
                <br />
                <em>Find your voice.</em>
              </h2>

              <p>
                Upload your favourite books and transform
                them into audiobooks with AI narration.
              </p>

              <button onClick={() => navigate("Create Audiobook")}>
                Enter the creation studio
                <ArrowUpRight size={17} />
              </button>

            </div>

          </section>

        </motion.main>
      )}

      {/* LIBRARY */}

      {page === "Library" && (
        <motion.main
          className="inner-page"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >

          <div className="inner-heading">

            <span>YOUR PERSONAL COLLECTION</span>

            <h1>
              The library<span>.</span>
            </h1>

            <p>
              Every story you've brought into your world.
            </p>

          </div>

          <div className="library-toolbar">

            <span>{allBooks.length} TITLES</span>

            <button onClick={() => navigate("Create Audiobook")}>
              <Plus size={16} />
              Add a book
            </button>

          </div>

          <div className="editorial-book-grid library-grid">

            {filteredBooks.map((book, index) => (
              <BookArtwork
                key={book.id || book.title}
                book={book}
                index={index}
                onPlay={selectBook}
              />
            ))}

          </div>

          {filteredBooks.length === 0 && (
            <div className="empty-library">
              <Library size={35} />
              <h2>No stories found.</h2>
              <p>Try another search or create an audiobook.</p>
            </div>
          )}

        </motion.main>
      )}

      {/* DISCOVER */}

      {page === "Discover" && (
        <motion.main
          className="inner-page discover-page"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >

          <div className="inner-heading">
            <span>EXPLORE THE WORLD OF LITERATURE</span>
            <h1>
              Discover <em>something new.</em>
            </h1>
            <p>
              Every genre holds another world waiting to be explored.
            </p>
          </div>

          <div className="discover-collections">

            {[
              ["Literary Classics", "gatsby", "Stories that never grow old."],
              ["Dystopian Worlds", "1984", "Imagine worlds beyond our own."],
              ["Philosophy & Ideas", "war", "Explore the minds that shaped history."],
              ["Gothic Stories", "frankenstein", "Darkness, mystery and imagination."]
            ].map(([name, theme, description]) => (
              <button
                className={`discover-collection discover-${theme}`}
                key={name}
                onClick={() => navigate("Library")}
              >
                <span>EXPLORE COLLECTION</span>
                <h2>{name}</h2>
                <p>{description}</p>
                <ArrowUpRight size={19} />
              </button>
            ))}

          </div>

        </motion.main>
      )}

      {/* CREATION STUDIO */}

      {page === "Create Audiobook" && (
        <motion.main
          className="inner-page studio-page"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >

          <div className="inner-heading">

            <span>SONORA CREATION STUDIO</span>

            <h1>
              Give words a <em>voice.</em>
            </h1>

            <p>
              Your next listening experience begins with a book.
            </p>

          </div>

          <div className="studio-layout">

            <div className="studio-form">

              <div className="studio-step">
                <span>01</span>
                <div>
                  <h2>Your manuscript</h2>
                  <p>Choose a book from your computer.</p>
                </div>
              </div>

              <input
                type="file"
                ref={fileInputRef}
                hidden
                accept=".pdf,.epub,.txt"
                onChange={(event) => {
                  setSelectedFile(event.target.files?.[0] || null);
                  setGenerationError("");
                  setGenerationMessage("");
                }}
              />

              <button
                className="manuscript-upload"
                onClick={() => fileInputRef.current?.click()}
                disabled={generating}
              >

                <div className="upload-icon">
                  {selectedFile ? (
                    <CheckCircle2 size={27} />
                  ) : (
                    <Upload size={27} />
                  )}
                </div>

                <strong>
                  {selectedFile
                    ? selectedFile.name
                    : "Bring your manuscript"}
                </strong>

                <span>
                  {selectedFile
                    ? "Your book is ready for narration."
                    : "Choose a PDF, EPUB or TXT file."}
                </span>

                <small>BROWSE FILES</small>

              </button>

              <div className="studio-step">
                <span>02</span>
                <div>
                  <h2>Choose a narrator</h2>
                  <p>Find the voice that suits your story.</p>
                </div>
              </div>

              <div className="narrator-grid">

                {[
                  ["en-US-AriaNeural", "Aria", "Edge · American female", "A"],
                  ["en-US-GuyNeural", "Guy", "Edge · American male", "G"],
                  ["en-US-JennyNeural", "Jenny", "Edge · American female", "J"],
                  ["en-GB-RyanNeural", "Ryan", "Edge · British male", "R"],
                  ["kokoro:af_heart", "Heart", "Kokoro · American female", "H"],
                  ["kokoro:af_bella", "Bella", "Kokoro · American female", "B"],
                  ["kokoro:af_nicole", "Nicole", "Kokoro · American female", "N"],
                  ["kokoro:af_sarah", "Sarah", "Kokoro · American female", "S"],
                  ["kokoro:af_sky", "Sky", "Kokoro · American female", "S"],
                  ["kokoro:af_alloy", "Alloy", "Kokoro · American female", "A"],
                  ["kokoro:af_aoede", "Aoede", "Kokoro · American female", "A"],
                  ["kokoro:af_kore", "Kore", "Kokoro · American female", "K"],
                  ["kokoro:af_nova", "Nova", "Kokoro · American female", "N"],
                  ["kokoro:af_river", "River", "Kokoro · American female", "R"],
                  ["kokoro:am_adam", "Adam", "Kokoro · American male", "A"],
                  ["kokoro:am_echo", "Echo", "Kokoro · American male", "E"],
                  ["kokoro:am_eric", "Eric", "Kokoro · American male", "E"],
                  ["kokoro:am_fenrir", "Fenrir", "Kokoro · American male", "F"],
                  ["kokoro:am_liam", "Liam", "Kokoro · American male", "L"],
                  ["kokoro:am_michael", "Michael", "Kokoro · American male", "M"],
                  ["kokoro:am_onyx", "Onyx", "Kokoro · American male", "O"],
                  ["kokoro:am_puck", "Puck", "Kokoro · American male", "P"],
                  ["kokoro:bf_alice", "Alice", "Kokoro · British female", "A"],
                  ["kokoro:bf_emma", "Emma", "Kokoro · British female", "E"],
                  ["kokoro:bf_isabella", "Isabella", "Kokoro · British female", "I"],
                  ["kokoro:bf_lily", "Lily", "Kokoro · British female", "L"],
                  ["kokoro:bm_daniel", "Daniel", "Kokoro · British male", "D"],
                  ["kokoro:bm_fable", "Fable", "Kokoro · British male", "F"],
                  ["kokoro:bm_george", "George", "Kokoro · British male", "G"],
                  ["kokoro:bm_lewis", "Lewis", "Kokoro · British male", "L"],
                  ["kokoro:hf_alpha", "Alpha", "Kokoro · Hindi female", "A"],
                  ["kokoro:hf_beta", "Beta", "Kokoro · Hindi female", "B"],
                  ["kokoro:hm_omega", "Omega", "Kokoro · Hindi male", "O"],
                  ["kokoro:hm_psi", "Psi", "Kokoro · Hindi male", "P"],
                  ["kokoro:jf_alpha", "Alpha", "Kokoro · Japanese female", "A"],
                  ["kokoro:jf_gongitsune", "Gongitsune", "Kokoro · Japanese female", "G"],
                  ["kokoro:jf_nezumi", "Nezumi", "Kokoro · Japanese female", "N"],
                  ["kokoro:jf_tebukuro", "Tebukuro", "Kokoro · Japanese female", "T"],
                  ["kokoro:jm_kumo", "Kumo", "Kokoro · Japanese male", "K"],
                  ["kokoro:ef_dora", "Dora", "Kokoro · Spanish female", "D"],
                  ["kokoro:em_alex", "Alex", "Kokoro · Spanish male", "A"],
                  ["kokoro:ff_siwis", "Siwis", "Kokoro · French female", "S"],
                  ["kokoro:if_sara", "Sara", "Kokoro · Italian female", "S"],
                  ["kokoro:im_nicola", "Nicola", "Kokoro · Italian male", "N"],
                  ["kokoro:pf_dora", "Dora", "Kokoro · Portuguese female", "D"],
                  ["kokoro:pm_alex", "Alex", "Kokoro · Portuguese male", "A"]
                ].map(([id, name, accent, letter]) => (
                  <button
                    key={id}
                    className={`narrator ${voice === id ? "narrator-selected" : ""}`}
                    onClick={() => setVoice(id)}
                  >

                    <div>{letter}</div>

                    <span>
                      <strong>{name}</strong>
                      <small>{accent}</small>
                    </span>

                    {voice === id && (
                      <CheckCircle2 size={17} />
                    )}

                  </button>
                ))}

              </div>

              {generationError && (
                <div className="generation-error">
                  {generationError}
                </div>
              )}

              {generationMessage && (
  <div className="generation-status">
    <AudioLines size={18} />
    <span>{generationMessage}</span>
  </div>
)}

{generating && (
  <div className="generation-progress">
    <div className="generation-progress-heading">
      <span>Generation progress</span>
      <strong>{generationProgress}%</strong>
    </div>

    <div className="generation-progress-track">
      <div
        className="generation-progress-fill"
        style={{ width: `${generationProgress}%` }}
      />
    </div>

    {generationChapters.length > 0 && (
      <div className="generation-chapters">
        {generationChapters.map((chapter) => (
          <div
            className="generation-chapter"
            key={chapter.index}
          >
            <span>
              Chapter {chapter.index}: {chapter.title}
            </span>

            <span className={`chapter-status ${chapter.status}`}>
              {chapter.status === "completed"
                ? "Completed"
                : chapter.status === "processing"
                ? "Generating..."
                : chapter.status === "failed"
                ? "Failed"
                : "Waiting"}
            </span>

            {chapter.status === "completed" && generationAudiobookId && (
              <a
                className="chapter-download"
                href={`${API}/api/audiobooks/${generationAudiobookId}/chapters/${chapter.index}/download`}
                download
              >
                Download MP3
              </a>
            )}
          </div>
        ))}
      </div>
    )}
  </div>
)}

              <button
                className="create-button"
                onClick={generateAudiobook}
                disabled={!selectedFile || generating}
              >
                <Sparkles size={18} />
                {generating
                  ? "Creating your audiobook..."
                  : "Create audiobook"}
              </button>

            </div>

            <aside className="studio-aside">

              <div className="studio-aside-art">
                <Headphones size={60} />
              </div>

              <span>THE SONORA EXPERIENCE</span>

              <h2>
                More than
                <br />
                words on a page.
              </h2>

              <p>
                Stories have a rhythm. A voice. An atmosphere.
                Bring them to life with Sonora.
              </p>

              <div className="studio-wave">
                {Array.from({ length: 35 }).map((_, index) => (
<i
  key={index}
  style={{
    "--i": index,
    "--bar-height": (index % 6) + 1,
  }}
/>                ))}
              </div>

            </aside>

          </div>

        </motion.main>
      )}

      {/* SETTINGS */}

      {page === "Settings" && (
        <main className="inner-page">
          <div className="inner-heading">
            <span>YOUR WORKSPACE</span>
            <h1>Settings.</h1>
            <p>Sonora Audiobook Studio · Version 0.4.0</p>
          </div>
        </main>
      )}

      {/* AUDIO PLAYER */}

      <AnimatePresence>

        {currentBook && playerOpen && (
          <motion.div
            className="expanded-player"
            initial={{ y: "100%" }}
            animate={{ y: 0 }}
            exit={{ y: "100%" }}
          >

            <button
              className="close-expanded"
              onClick={() => setPlayerOpen(false)}
            >
              <X size={21} />
            </button>

            <div className={`expanded-art cover-${currentBook.theme}`}>
              <BookOpen size={75} />
            </div>

            <span>NOW PLAYING</span>

            <h2>{currentBook.title}</h2>

            <p>{currentBook.author}</p>

            <section className="player-chapter-list">
              <div className="player-chapter-heading">
                <strong>CHAPTERS</strong>
                <span>{playerChapters.length}</span>
              </div>
              {chaptersLoading ? (
                <p className="player-chapter-empty">Loading chapters...</p>
              ) : playerChapters.length === 0 ? (
                <p className="player-chapter-empty">No chapter audio is available yet.</p>
              ) : (
                playerChapters.map((chapter) => (
                  <button
                    className={`player-chapter ${currentBook.activeChapterIndex === chapter.index ? "active" : ""}`}
                    key={chapter.index}
                    disabled={chapter.status !== "completed"}
                    onClick={() => playChapter(chapter)}
                  >
                    <span className="player-chapter-number">{String(chapter.index).padStart(2, "0")}</span>
                    <span className="player-chapter-title">{chapter.title}</span>
                    <span className="player-chapter-action">
                      {currentBook.activeChapterIndex === chapter.index && playing
                        ? "PLAYING"
                        : chapter.status === "completed" ? "PLAY" : chapter.status.toUpperCase()}
                    </span>
                  </button>
                ))
              )}
            </section>

            <div className="expanded-controls">

              <button
                onClick={() => {
                  if (audioRef.current) {
                    audioRef.current.currentTime = 0;
                  }
                }}
              >
                <SkipBack size={21} />
              </button>

              <button
                className="expanded-play"
                onClick={togglePlayback}
              >
                {playing ? (
                  <Pause size={23} />
                ) : (
                  <Play size={23} />
                )}
              </button>

              <button
                onClick={() => {
                  if (audioRef.current) {
                    audioRef.current.currentTime = Math.min(
                      duration,
                      currentTime + 15
                    );
                  }
                }}
              >
                <SkipForward size={21} />
              </button>

            </div>

            <div className="expanded-timeline">

              <span>{formatTime(currentTime)}</span>

              <input
                type="range"
                min="0"
                max={duration || 100}
                value={Math.min(currentTime, duration || 100)}
                onChange={seekAudio}
              />

              <span>{formatTime(duration)}</span>

            </div>

          </motion.div>
        )}

      </AnimatePresence>

      {/* MINI PLAYER */}

      {DONATE_URL && (
        <a className="sonora-donate-link" href={DONATE_URL} target="_blank" rel="noreferrer">
          Support Sonora
        </a>
      )}

      <footer className="mini-player">

        <button
          className="mini-player-book"
          onClick={() => currentBook && setPlayerOpen(true)}
        >

          <div className={`mini-player-cover cover-${currentBook?.theme || "gatsby"}`}>
            <BookOpen size={19} />
          </div>

          <div>
            <strong>
              {currentBook?.title || "Welcome to Sonora"}
            </strong>
            <span>
              {currentBook?.author || "Choose a story to begin"}
            </span>
          </div>

        </button>

        <div className="mini-player-controls">

          <button
            onClick={() => {
              if (audioRef.current) {
                audioRef.current.currentTime = 0;
              }
            }}
          >
            <SkipBack size={17} />
          </button>

          <button
            className="mini-play"
            onClick={togglePlayback}
          >
            {playing ? (
              <Pause size={17} />
            ) : (
              <Play size={17} />
            )}
          </button>

          <button
            onClick={() => {
              if (audioRef.current) {
                audioRef.current.currentTime = Math.min(
                  duration,
                  currentTime + 15
                );
              }
            }}
          >
            <SkipForward size={17} />
          </button>

        </div>

        <div className="mini-player-volume">

          {volume === 0 ? (
            <VolumeX size={17} />
          ) : (
            <Volume2 size={17} />
          )}

          <input
            type="range"
            min="0"
            max="1"
            step="0.01"
            value={volume}
            onChange={(event) =>
              setVolume(Number(event.target.value))
            }
          />

        </div>

      </footer>

    </div>
  );
}


// BOOK ARTWORK COMPONENT

function BookArtwork({ book, index, onPlay }) {
  return (
    <motion.article
      className="editorial-book"
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.07 }}
      whileHover={{ y: -6 }}
    >

      <div className={`editorial-cover cover-${book.theme}`}>

        <div className="editorial-cover-label">
          {book.genre}
        </div>

        <div className="editorial-cover-title">
          {book.title}
        </div>

        <div className="editorial-cover-author">
          {book.author}
        </div>

        <button onClick={() => onPlay(book)}>
          <Play size={18} fill="currentColor" />
        </button>

      </div>

      <div className="editorial-book-info">
        <h3>{book.title}</h3>
        <p>{book.author}</p>
      </div>

    </motion.article>
  );
}

export default App;