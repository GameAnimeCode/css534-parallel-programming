#include <cstdlib> // getenv
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>

#define MAX 5

using namespace std;

// Returns the name of the file being read, or "" if Hadoop did not set it.
string getInputFileName()
{
  const char *inputFile = getenv("mapreduce_map_input_file");
  if (inputFile == nullptr)
  {
    return "";
  }

  string fileName = inputFile;
  size_t slash = fileName.rfind('/');
  if (slash != string::npos)
  {
    fileName = fileName.substr(slash + 1);
  }

  return fileName;
}

int main()
{
  // Ingest keywords and set their count to 0.
  unordered_map<string, int> keywordCount;
  keywordCount.reserve(MAX);
  for (int nKeys = 0; nKeys < MAX; nKeys++)
  {
    string keyName = "key" + to_string(nKeys);
    const char *value = getenv(keyName.c_str());
    if (value == nullptr || value[0] == '\0')
    {
      break;
    }
    keywordCount[value] = 0;
  }
  if (keywordCount.empty())
  {
    cerr << "Error: no keywords set (key0..key4)\n";
    return 1;
  }

  // The name of the current file being read.
  string fileName = getInputFileName();
  if (fileName.empty())
  {
    cerr << "Error: mapreduce_map_input_file is not set\n";
    return 1;
  }

  string line;
  // Read line-by-line from stdin.
  while (getline(cin, line))
  {
    istringstream stream(line);
    string token;
    // Tokenize on empty space and increment keyword count.
    while (stream >> token)
    {
      auto it = keywordCount.find(token);
      if (it != keywordCount.end())
      {
        it->second += 1;
      }
    }
  }

  // Emit "keyword\tfilename count", only for keywords that appear.
  for (const auto &[keyword, count] : keywordCount)
  {
    if (count > 0)
    {
      cout << keyword << '\t' << fileName << ' ' << count << '\n';
    }
  }

  return 0;
}
