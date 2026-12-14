import { useState, useRef, useEffect, useCallback } from "react";
import "./App.css";

const API_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

function App() {
  const [userId, setUserId] = useState("1");
  const [currentSong, setCurrentSong] = useState("");
  const [category, setCategory] = useState("");
  const [mood, setMood] = useState("");
  const [currentTrack, setCurrentTrack] = useState(null);
  const [nextRecommendation, setNextRecommendation] = useState(null);
  const [video, setVideo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [playerReady, setPlayerReady] = useState(false);

  // Catalog, search, history, and likes state
  const [activeTab, setActiveTab] = useState("browse");
  const [songs, setSongs] = useState([]);
  const [songsOffset, setSongsOffset] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [historyList, setHistoryList] = useState([]);
  const [likesList, setLikesList] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(false);

  const playerRef = useRef(null);
  const currentTrackRef = useRef(null);
  const videoRef = useRef(null);
  const loadingRef = useRef(false);
  const startedRef = useRef(false);
  const nextSongRef = useRef(null);
  const requestIdRef = useRef(0);

  const SONGS_PAGE_SIZE = 24;

  useEffect(() => {
    currentTrackRef.current = currentTrack;
  }, [currentTrack]);

  useEffect(() => {
    videoRef.current = video;
  }, [video]);

  const likedTrackIds = new Set(
    likesList.map((item) => String(item.track_id || item.song_id))
  );

  const loadHistory = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/history/${Number(userId) || 1}`);
      if (response.ok) {
        const data = await response.json();
        setHistoryList(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.warn("Could not load history:", err);
    }
  }, [userId]);

  const loadLikes = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/likes/${Number(userId) || 1}`);
      if (response.ok) {
        const data = await response.json();
        setLikesList(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.warn("Could not load likes:", err);
    }
  }, [userId]);

  const loadSongs = useCallback(
    async (offsetValue = 0) => {
      setCatalogLoading(true);
      try {
        const params = new URLSearchParams({
          limit: String(SONGS_PAGE_SIZE),
          offset: String(offsetValue),
        });
        if (category) params.set("category", category);
        if (mood) params.set("mood", mood);

        const response = await fetch(`${API_URL}/songs?${params.toString()}`);
        if (!response.ok) {
          throw new Error("Could not load songs.");
        }
        const data = await response.json();
        setSongs(Array.isArray(data) ? data : []);
        setSongsOffset(offsetValue);
      } catch (err) {
        setError(err.message || "Could not load song list.");
      } finally {
        setCatalogLoading(false);
      }
    },
    [category, mood]
  );

  useEffect(() => {
    void loadSongs(0);
  }, [loadSongs]);

  useEffect(() => {
    void loadHistory();
    void loadLikes();
  }, [loadHistory, loadLikes]);

  const runSearch = async (queryText = searchQuery) => {
    const trimmed = queryText.trim();
    if (!trimmed) {
      setSearchResults(null);
      return;
    }

    setCatalogLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ query: trimmed });
      if (category) params.set("category", category);
      if (mood) params.set("mood", mood);

      const response = await fetch(`${API_URL}/search?${params.toString()}`);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Search failed.");
      }
      setSearchResults(Array.isArray(data) ? data : []);
      setActiveTab("browse");
    } catch (err) {
      setError(err.message || "Could not search songs.");
    } finally {
      setCatalogLoading(false);
    }
  };

  const saveHistory = useCallback(
    async (song) => {
      if (!song) return;

      try {
        const response = await fetch(`${API_URL}/history`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: Number(userId) || 1,
            track_id: String(song.track_id || song.song_id),
          }),
        });

        if (response.ok) {
          void loadHistory();
        } else {
          console.warn("History could not be saved.");
        }
      } catch (err) {
        console.error("History error:", err);
      }
    },
    [userId, loadHistory]
  );

  const handleLike = async (song) => {
    if (!song) return;
    const trackId = String(song.track_id || song.song_id);

    try {
      const response = await fetch(`${API_URL}/like`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: Number(userId) || 1,
          track_id: trackId,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Could not like song.");
      }
      setStatusMessage(
        `${data.message || "Liked"}: ${song.track_name || trackId}`
      );
      void loadLikes();
    } catch (err) {
      setError(err.message || "Could not save like.");
    }
  };

  const fetchNextRecommendationPreview = useCallback(
    async (songName) => {
      try {
        const recParams = new URLSearchParams({
          user_id: String(Number(userId) || 1),
          current_song: songName,
        });

        if (category) recParams.set("category", category);
        if (mood) recParams.set("mood", mood);

        const recResponse = await fetch(
          `${API_URL}/recommendations?${recParams.toString()}`
        );

        const recData = await recResponse.json();
        if (recResponse.ok && Array.isArray(recData) && recData.length) {
          setNextRecommendation(recData[0]);
        } else {
          setNextRecommendation(null);
        }
      } catch (recError) {
        console.warn("Could not load next recommendation:", recError);
      }
    },
    [userId, category, mood]
  );

  const fetchNextSong = useCallback(
    async (songName, excludeId = null) => {
      if (!songName?.trim() || loadingRef.current) return;

      loadingRef.current = true;
      setLoading(true);
      setError("");
      setStatusMessage("");

      const requestId = ++requestIdRef.current;

      try {
        const params = new URLSearchParams({
          user_id: String(Number(userId) || 1),
          current_song: songName.trim(),
        });

        if (excludeId != null) {
          params.set("exclude_track_id", String(excludeId));
        }

        if (category) params.set("category", category);
        if (mood) params.set("mood", mood);

        const response = await fetch(
          `${API_URL}/next-song?${params.toString()}`
        );

        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.detail || "Next song could not be found.");
        }

        if (requestId !== requestIdRef.current) return;

        if (
          !data.song ||
          !data.video?.video_id ||
          String(data.song.track_id) === String(excludeId)
        ) {
          throw new Error("The API did not return a different playable song.");
        }

        setCurrentTrack(data.song);
        currentTrackRef.current = data.song;

        setCurrentSong(data.song.track_name || songName);
        setNextRecommendation(null);

        setVideo(data.video);
        videoRef.current = data.video;
        startedRef.current = true;

        await saveHistory(data.song);
        void fetchNextRecommendationPreview(data.song.track_name);
      } catch (err) {
        if (requestId === requestIdRef.current) {
          setError(err.message || "Could not load the next song.");
        }
      } finally {
        if (requestId === requestIdRef.current) {
          loadingRef.current = false;
          setLoading(false);
        }
      }
    },
    [userId, category, mood, saveHistory, fetchNextRecommendationPreview]
  );

  // Start by playing the song entered or clicked by the user.
  const startPlayback = async (overrideSongName = null) => {
    const targetName =
      typeof overrideSongName === "string"
        ? overrideSongName.trim()
        : currentSong.trim();

    if (!targetName || loadingRef.current) {
      if (!targetName) {
        setError("Please enter a song name.");
      }
      return;
    }

    if (typeof overrideSongName === "string") {
      setCurrentSong(overrideSongName);
    }

    loadingRef.current = true;
    setLoading(true);
    setError("");
    setStatusMessage("");
    setNextRecommendation(null);
    setVideo(null);
    setCurrentTrack(null);
    startedRef.current = false;

    try {
      const params = new URLSearchParams({
        current_song: targetName,
      });

      const response = await fetch(`${API_URL}/play-song?${params.toString()}`);

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Could not play this song.");
      }

      setCurrentTrack(data.song);
      currentTrackRef.current = data.song;

      setVideo(data.video);
      videoRef.current = data.video;

      startedRef.current = true;

      await saveHistory(data.song);
      await fetchNextRecommendationPreview(data.song.track_name);
    } catch (err) {
      setError(err.message || "Could not start playback.");
    } finally {
      loadingRef.current = false;
      setLoading(false);
    }
  };

  const playNextAutomatically = useCallback(async () => {
    if (loadingRef.current || !startedRef.current) return;

    const playing = currentTrackRef.current;
    if (!playing) return;

    await fetchNextSong(playing.track_name, playing.track_id);
  }, [fetchNextSong]);

  useEffect(() => {
    nextSongRef.current = playNextAutomatically;
  }, [playNextAutomatically]);

  // Initialize the YouTube IFrame API once per video ID.
  useEffect(() => {
    if (!video?.video_id) return;

    let cancelled = false;
    let instance = null;

    setPlayerReady(false);

    const createPlayer = () => {
      if (cancelled || !window.YT?.Player) return;

      const target = document.getElementById("tunesense-player");
      if (!target) return;

      if (playerRef.current) {
        try {
          playerRef.current.destroy();
        } catch {
          // Ignore cleanup errors.
        }
        playerRef.current = null;
      }

      instance = new window.YT.Player(target, {
        width: "100%",
        height: "315",
        videoId: video.video_id,
        playerVars: {
          playsinline: 1,
          autoplay: 1,
          origin: window.location.origin,
        },
        events: {
          onReady: (event) => {
            if (cancelled) return;

            playerRef.current = event.target;
            setPlayerReady(true);
            event.target.playVideo();
          },

          onStateChange: (event) => {
            if (
              event.data === window.YT.PlayerState.ENDED &&
              startedRef.current
            ) {
              void nextSongRef.current?.();
            }
          },

          onError: (event) => {
            console.error("YouTube player error:", event.data);
            setError(
              "This YouTube video could not be played. Try Next Song or another track."
            );
          },
        },
      });

      playerRef.current = instance;
    };

    const loadYouTubeAPI = () => {
      if (window.YT?.Player) {
        createPlayer();
        return;
      }

      const existing = document.querySelector(
        'script[data-tunesense-youtube="true"]'
      );

      if (!existing) {
        const script = document.createElement("script");
        script.src = "https://www.youtube.com/iframe_api";
        script.dataset.tunesenseYoutube = "true";
        document.head.appendChild(script);
      }

      const oldCallback = window.onYouTubeIframeAPIReady;

      window.onYouTubeIframeAPIReady = () => {
        if (typeof oldCallback === "function") oldCallback();
        createPlayer();
      };
    };

    loadYouTubeAPI();

    return () => {
      cancelled = true;

      if (playerRef.current) {
        try {
          playerRef.current.destroy();
        } catch {
          // Ignore cleanup errors.
        }
        playerRef.current = null;
      }
    };
  }, [video?.video_id]);

  const displayedSongs = searchResults !== null ? searchResults : songs;

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>🎵 TuneSense</h1>
          <p>AI Music Recommendation System</p>
        </div>

        <div className="user-box">
          <label htmlFor="userId">User ID</label>
          <input
            id="userId"
            type="number"
            min="1"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
          />
        </div>
      </header>

      <main>
        <section className="search-card">
          <h2>Play Your Song 🎧</h2>

          <div className="form-group">
            <label htmlFor="currentSong">Song Name</label>
            <input
              id="currentSong"
              type="text"
              placeholder="e.g. Dil To Hai Dil or Dance Monkey"
              value={currentSong}
              onChange={(e) => setCurrentSong(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !loading) {
                  void startPlayback();
                }
              }}
            />
          </div>

          <div className="filters">
            <div className="form-group">
              <label htmlFor="category">Category</label>
              <select
                id="category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="">Any Category</option>
                <option value="pop">Pop</option>
                <option value="hip hop">Hip Hop</option>
                <option value="rock">Rock</option>
                <option value="edm">EDM</option>
                <option value="rap">Rap</option>
                <option value="latin">Latin</option>
                <option value="r&b">R&amp;B</option>
                <option value="hindi">Hindi</option>
                <option value="marathi">Marathi</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="mood">Mood</label>
              <select
                id="mood"
                value={mood}
                onChange={(e) => setMood(e.target.value)}
              >
                <option value="">Any Mood</option>
                <option value="happy">Happy</option>
                <option value="sad">Sad</option>
                <option value="energetic">Energetic</option>
                <option value="relaxing">Relaxing</option>
                <option value="intense">Intense</option>
                <option value="balanced">Balanced</option>
              </select>
            </div>
          </div>

          <button
            className="recommend-button"
            onClick={() => void startPlayback()}
            disabled={loading}
          >
            {loading ? "Loading song..." : "▶ Play Song"}
          </button>

          {statusMessage && <p className="status-banner">{statusMessage}</p>}
          {error && <p className="error">{error}</p>}
        </section>

        {currentTrack && video && (
          <section className="search-card card-spacer">
            <div className="now-playing-header">
              <div>
                <h2>▶ Now Playing</h2>
                <h3>{currentTrack.track_name}</h3>
                <p>{currentTrack.track_artist || "Unknown Artist"}</p>
                <div className="tags">
                  {currentTrack.genre && <span>{currentTrack.genre}</span>}
                  {currentTrack.subgenre && (
                    <span>{currentTrack.subgenre}</span>
                  )}
                  {currentTrack.mood && <span>{currentTrack.mood}</span>}
                </div>
              </div>

              <div className="player-actions">
                <button
                  className="like-btn"
                  onClick={() => void handleLike(currentTrack)}
                >
                  {likedTrackIds.has(String(currentTrack.track_id))
                    ? "♥ Liked"
                    : "♡ Like"}
                </button>
                <button
                  className="next-btn"
                  disabled={loading}
                  onClick={() =>
                    void fetchNextSong(
                      currentTrack.track_name,
                      currentTrack.track_id
                    )
                  }
                >
                  ⏭ Next Song
                </button>
              </div>
            </div>

            <div id="tunesense-player" className="player-frame" />

            {!playerReady && <p>Loading player...</p>}
          </section>
        )}

        {nextRecommendation && (
          <section className="search-card card-spacer">
            <div className="now-playing-header">
              <div>
                <h2>✨ Next AI Recommended Song</h2>
                <h3>{nextRecommendation.track_name}</h3>
                <p>{nextRecommendation.track_artist || "Unknown Artist"}</p>
                <div className="tags">
                  {nextRecommendation.genre && (
                    <span>{nextRecommendation.genre}</span>
                  )}
                  {nextRecommendation.mood && (
                    <span>{nextRecommendation.mood}</span>
                  )}
                  {typeof nextRecommendation.similarity === "number" && (
                    <span>
                      Match: {(nextRecommendation.similarity * 100).toFixed(0)}%
                    </span>
                  )}
                </div>
              </div>
              <button
                className="play"
                disabled={loading}
                onClick={() =>
                  void startPlayback(nextRecommendation.track_name)
                }
              >
                ▶ Play Recommended
              </button>
            </div>
          </section>
        )}

        <section className="recommendations">
          <div className="search-bar-row">
            <input
              type="text"
              placeholder="Search songs or artists..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  void runSearch();
                }
              }}
            />
            <button
              className="play"
              disabled={catalogLoading}
              onClick={() => void runSearch()}
            >
              🔍 Search
            </button>
            {searchResults !== null && (
              <button
                className="like"
                onClick={() => {
                  setSearchQuery("");
                  setSearchResults(null);
                }}
              >
                Clear
              </button>
            )}
          </div>

          <div className="tabs">
            <button
              className={`tab-btn ${activeTab === "browse" ? "active" : ""}`}
              onClick={() => setActiveTab("browse")}
            >
              {searchResults !== null
                ? `Search Results (${searchResults.length})`
                : `Browse Songs (${songs.length})`}
            </button>
            <button
              className={`tab-btn ${activeTab === "history" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("history");
                void loadHistory();
              }}
            >
              Listening History ({historyList.length})
            </button>
            <button
              className={`tab-btn ${activeTab === "likes" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("likes");
                void loadLikes();
              }}
            >
              Liked Songs ({likesList.length})
            </button>
          </div>

          {activeTab === "browse" && (
            <>
              {catalogLoading ? (
                <div className="empty">Loading songs...</div>
              ) : displayedSongs.length === 0 ? (
                <div className="empty">
                  <div className="empty-icon">🎶</div>
                  <h3>No songs found</h3>
                  <p>Try another search term or clear category/mood filters.</p>
                </div>
              ) : (
                <>
                  <div className="song-grid">
                    {displayedSongs.map((song) => (
                      <div className="song-card" key={song.track_id}>
                        <div className="album">🎵</div>
                        <div className="song-info">
                          <h3>{song.track_name}</h3>
                          <p className="artist">
                            {song.track_artist || "Unknown Artist"}
                          </p>
                          <div className="tags">
                            {song.genre && <span>{song.genre}</span>}
                            {song.subgenre && <span>{song.subgenre}</span>}
                            {song.mood && <span>{song.mood}</span>}
                          </div>
                        </div>
                        <div className="actions">
                          <button
                            className="play"
                            disabled={loading}
                            onClick={() => void startPlayback(song.track_name)}
                          >
                            ▶ Play
                          </button>
                          <button
                            className="like"
                            onClick={() => void handleLike(song)}
                          >
                            {likedTrackIds.has(String(song.track_id))
                              ? "♥"
                              : "♡"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>

                  {searchResults === null && (
                    <div className="pagination">
                      <button
                        className="like"
                        disabled={songsOffset === 0 || catalogLoading}
                        onClick={() =>
                          void loadSongs(Math.max(0, songsOffset - SONGS_PAGE_SIZE))
                        }
                      >
                        ← Previous
                      </button>
                      <span>
                        Showing {songsOffset + 1}–{songsOffset + songs.length}
                      </span>
                      <button
                        className="like"
                        disabled={
                          songs.length < SONGS_PAGE_SIZE || catalogLoading
                        }
                        onClick={() =>
                          void loadSongs(songsOffset + SONGS_PAGE_SIZE)
                        }
                      >
                        Next →
                      </button>
                    </div>
                  )}
                </>
              )}
            </>
          )}

          {activeTab === "history" && (
            <>
              {historyList.length === 0 ? (
                <div className="empty">
                  <div className="empty-icon">🕒</div>
                  <h3>No listening history yet</h3>
                  <p>Play a song to start tracking history for User {userId}.</p>
                </div>
              ) : (
                <div className="song-grid">
                  {historyList.map((item, idx) => (
                    <div
                      className="song-card"
                      key={`${item.song_id}-${item.played_at}-${idx}`}
                    >
                      <div className="album">🕒</div>
                      <div className="song-info">
                        <h3>{item.track_name || item.song_id}</h3>
                        <p className="artist">
                          {item.track_artist || "Unknown Artist"}
                        </p>
                        <div className="tags">
                          {item.genre && <span>{item.genre}</span>}
                          {item.mood && <span>{item.mood}</span>}
                          {item.played_at && (
                            <span>
                              {new Date(item.played_at).toLocaleString()}
                            </span>
                          )}
                        </div>
                      </div>
                      {item.track_name && (
                        <div className="actions">
                          <button
                            className="play"
                            disabled={loading}
                            onClick={() => void startPlayback(item.track_name)}
                          >
                            ▶ Play
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          {activeTab === "likes" && (
            <>
              {likesList.length === 0 ? (
                <div className="empty">
                  <div className="empty-icon">♥</div>
                  <h3>No liked songs yet</h3>
                  <p>Click ♡ on any song to save it for User {userId}.</p>
                </div>
              ) : (
                <div className="song-grid">
                  {likesList.map((item) => (
                    <div className="song-card" key={item.song_id}>
                      <div className="album">♥</div>
                      <div className="song-info">
                        <h3>{item.track_name || item.song_id}</h3>
                        <p className="artist">
                          {item.track_artist || "Unknown Artist"}
                        </p>
                        <div className="tags">
                          {item.genre && <span>{item.genre}</span>}
                          {item.mood && <span>{item.mood}</span>}
                        </div>
                      </div>
                      {item.track_name && (
                        <div className="actions">
                          <button
                            className="play"
                            disabled={loading}
                            onClick={() => void startPlayback(item.track_name)}
                          >
                            ▶ Play
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </main>

      <footer>🎵 TuneSense AI Music Recommendation System</footer>
    </div>
  );
}

export default App;
