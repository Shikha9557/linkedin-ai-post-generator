function EmojiSelector({ emojiLevel, setEmojiLevel }) {
  return (
    <div>
      <h2>Emoji Level</h2>

      <select
        value={emojiLevel}
        onChange={(e) => setEmojiLevel(e.target.value)}
      >
        <option value="None">None</option>
        <option value="Low">Low</option>
        <option value="Medium">Medium</option>
        <option value="High">High</option>
      </select>
    </div>
  );
}

export default EmojiSelector;