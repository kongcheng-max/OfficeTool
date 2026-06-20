interface TopQuestionsProps {
  questions: Array<{ question: string; count: number }>
}

export default function TopQuestions({ questions }: TopQuestionsProps) {
  return (
    <div className="bg-white rounded-lg shadow-sm border p-4">
      <h4 className="font-medium text-gray-600 mb-3">高频问题</h4>
      {questions.length === 0 ? (
        <p className="text-gray-400 text-sm">暂无数据</p>
      ) : (
        <ol className="space-y-2">
          {questions.map((q, i) => (
            <li key={i} className="flex justify-between text-sm">
              <span className="text-gray-700 truncate max-w-[250px]">
                {q.question}
              </span>
              <span className="text-gray-400 font-mono">{q.count}次</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
