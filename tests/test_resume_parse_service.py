from unittest.mock import Mock

from src.resume_parse_service import ResumeDocument, parse_and_index


def test_parsed_fields_are_indexed_after_parse():
    client = Mock()
    client.parse.return_value = {"name": "Ada", "skills": ["Next.js"]}
    result = parse_and_index(ResumeDocument(b"pdf", "developer-resumes", [0.1]), client)
    client.index.assert_called_once_with("developer-resumes", [0.1], client.parse.return_value)
    assert result.fields["skills"] == ["Next.js"]
    assert result.indexed is True
