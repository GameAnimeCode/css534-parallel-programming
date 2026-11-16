#include <algorithm> // sort
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>

#include "Timer.h"
#include "mpi.h"

using namespace std;
namespace fs = std::filesystem;

int myRank;           // Rank of this process.
int nProcs;           // Number of processes.
const int master = 0; // Rank that collects and prints the results.
const int tag = 0;    // Tag for all messages.

// Returns the names of the regular files in the directory at path, or an
// empty list if path is not a directory.
vector<string> getFileNames(const string &path)
{
  vector<string> fileNames;
  if (fs::exists(path) && fs::is_directory(path))
  {
    for (const auto &entry : fs::directory_iterator(path))
    {
      if (fs::is_regular_file(entry.status()))
      {
        fileNames.push_back(entry.path().filename().string());
      }
    }
  }

  return fileNames;
}

// Counts the keywords in this rank's share of the files (map), then collects
// every rank's "filename count" lists on the master and prints them (reduce).
void invertedIndexing(const string &inputPath, const vector<string> &keywords,
                      const vector<string> &fileNames)
{
  // Per keyword: " filename count filename count ..." for this rank's files.
  vector<string> emits(keywords.size());

  // Map
  // Occurrences of each keyword in the current file.
  unordered_map<string, int> keywordCount;
  keywordCount.reserve(keywords.size());
  for (const string &keyword : keywords)
  {
    keywordCount[keyword] = 0;
  }

  // Each rank takes files myRank, myRank + nProcs, myRank + 2 * nProcs, ...
  for (size_t i = myRank; i < fileNames.size(); i += nProcs)
  {
    for (auto &[_, count] : keywordCount)
    {
      count = 0;
    }

    // Stop all ranks on an unreadable file.
    ifstream infile(inputPath + "/" + fileNames[i]);
    if (!infile)
    {
      cerr << "rank[" << myRank << "]: Error: cannot open " << inputPath << "/"
           << fileNames[i] << '\n';
      MPI_Abort(MPI_COMM_WORLD, 1);
    }

    // Tokenize on whitespace and increment the keyword counts.
    string word;
    while (infile >> word)
    {
      auto it = keywordCount.find(word);
      if (it != keywordCount.end())
      {
        it->second += 1;
      }
    }

    // Append " filename count" for each keyword that appears in this file.
    for (size_t j = 0; j < keywords.size(); j++)
    {
      int count = keywordCount.at(keywords[j]);
      if (count > 0)
      {
        emits[j] += " " + fileNames[i] + " " + to_string(count);
      }
    }
  }

  // Reduce
  // For each keyword, the workers send their list as a length and
  // then its characters, and the master appends them in rank order.
  for (size_t j = 0; j < keywords.size(); j++)
  {
    if (myRank == master)
    {
      for (int worker = 1; worker < nProcs; worker++)
      {
        int bufferLength;
        MPI_Recv(&bufferLength, 1, MPI_INT, worker, tag, MPI_COMM_WORLD,
                 MPI_STATUS_IGNORE);

        string buffer(bufferLength, '\0');
        MPI_Recv(buffer.data(), bufferLength, MPI_CHAR, worker, tag,
                 MPI_COMM_WORLD, MPI_STATUS_IGNORE);

        emits[j] += buffer;
      }

      // Print only keywords that appear somewhere.
      if (!emits[j].empty())
      {
        cout << keywords[j] << '\t' << emits[j] << endl;
      }
    }
    else
    {
      int bufferLength = static_cast<int>(emits[j].size());
      MPI_Send(&bufferLength, 1, MPI_INT, master, tag, MPI_COMM_WORLD);
      MPI_Send(emits[j].data(), bufferLength, MPI_CHAR, master, tag,
               MPI_COMM_WORLD);
    }
  }
}

int main(int argc, char *argv[])
{
  MPI_Init(&argc, &argv);
  MPI_Comm_rank(MPI_COMM_WORLD, &myRank);
  MPI_Comm_size(MPI_COMM_WORLD, &nProcs);

  // Protect against bad args.
  if (argc < 3)
  {
    if (myRank == master)
    {
      cerr << "usage: mpirun -np N " << argv[0]
           << " input_path keyword [keyword ...]\n";
    }
    MPI_Finalize();
    return 1;
  }

  // argv[1] is the input directory; argv[2] and later are the keywords.
  string inputPath = argv[1];
  vector<string> keywords;
  for (int i = 2; i < argc; i++)
  {
    keywords.push_back(argv[i]);
  }

  // Debugging.
  if (myRank == master)
  {
    cout << "rank[" << myRank << "]: input_path = " << inputPath << endl;
    for (const string &key : keywords)
    {
      cout << "rank[" << myRank << "]: keyword = " << key << endl;
    }
  }

  // Start the computation.
  Timer timer;
  timer.start();

  // Sort the file names so every rank splits them the same way.
  vector<string> fileNames = getFileNames(inputPath);
  std::sort(fileNames.begin(), fileNames.end());

  invertedIndexing(inputPath, keywords, fileNames);

  // Elapsed time in microseconds.
  if (myRank == master)
  {
    cout << "elapsed time = " << timer.lap() << endl;
  }

  MPI_Finalize();
  return 0;
}
