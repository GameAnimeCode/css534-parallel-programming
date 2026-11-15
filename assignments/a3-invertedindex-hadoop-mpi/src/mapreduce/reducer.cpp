#include <iostream>
#include <map>
#include <stdexcept>
#include <string>

using namespace std;

map<string, int> docMap; // Total count per file name for the current keyword.
string keyword;          // The keyword whose lines are being read.

// Emit "keyword\tfilename count filename count ..." for the current keyword,
// then clear the totals for the next one.
void emit()
{
  string docList;
  for (map<string, int>::iterator it = docMap.begin(); it != docMap.end(); ++it)
  {
    docList += it->first + " " + to_string(it->second) + " ";
  }

  if (!docList.empty())
  {
    cout << keyword << '\t' << docList << '\n';
  }
  docMap.clear();
}

// Splits "keyword\tfilename count" into its three parts. Returns false if the
// line has no tab, no space after the tab, or a count that is not an int.
bool parseLine(const string &line, string &newKeyword, string &fileName,
               int &count)
{
  size_t tab = line.find('\t');
  if (tab == string::npos)
  {
    return false;
  }
  size_t space = line.find(' ', tab + 1);
  if (space == string::npos)
  {
    return false;
  }

  // stoi throws invalid_argument or out_of_range, both logic_errors.
  try
  {
    count = stoi(line.substr(space + 1));
  }
  catch (const logic_error &)
  {
    return false;
  }

  newKeyword = line.substr(0, tab);
  fileName = line.substr(tab + 1, space - tab - 1);
  return true;
}

int main()
{
  string line;
  string newKeyword;
  string fileName;
  int count;

  // Read "keyword\tfilename count" lines from stdin, sorted by keyword.
  while (getline(cin, line))
  {
    if (!parseLine(line, newKeyword, fileName, count))
    {
      cerr << "Error: Malformed input for reducer.\n"
           << "\tExpected: keyword\\tfilename count\n"
           << "\tActual: " << line << '\n';
      return 1;
    }

    // A new keyword means the previous one has all of its lines.
    if (newKeyword != keyword)
    {
      emit();
      keyword = newKeyword;
    }

    // Add to the file's total; a missing entry starts at 0.
    docMap[fileName] += count;
  }

  emit();

  return 0;
}
