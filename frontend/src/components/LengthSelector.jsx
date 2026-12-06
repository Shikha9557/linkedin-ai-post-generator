function LengthSelector({ length, setLength }) {
  return (
    <div>
      <h2>Length</h2>

      <select
        value={length}
        onChange={(e) => setLength(e.target.value)}
      >
        <option value="Short">Short</option>
        <option value="Medium">Medium</option>
        <option value="Long">Long</option>
      </select>
    </div>
  );
}

export default LengthSelector;