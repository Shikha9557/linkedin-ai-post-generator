function ToneSelector({ tone, setTone }) {
  return (
    <div>
      <h2>Tone</h2>

      <select
        value={tone}
        onChange={(e) => setTone(e.target.value)}
      >
        <option value="Professional">Professional</option>
        <option value="Casual">Casual</option>
        <option value="Storytelling">Storytelling</option>
        <option value="Technical">Technical</option>
        <option value="Founder">Founder</option>
      </select>
    </div>
  );
}

export default ToneSelector;