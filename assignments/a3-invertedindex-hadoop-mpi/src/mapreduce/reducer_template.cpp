#include <iostream>
#include <string>
#include <map>

// Use map to manage if the filename has been populated already
std::map<std::string, int> docMap;
std::string keyword;

void emit( ) {
  // show content:
  std::string docList;
  for ( std::map<std::string,int>::iterator it = docMap.begin( ); it != docMap.end( ); ++it )
    docList += it->first + " " + std::to_string( it->second ) + " ";
  
  if ( !docList.empty( ) ) {
    std::cout << keyword << "\t" << docList << "\n";
  }
  docMap.clear( );
}

int main() {
    std::string line;
    std::string new_keyword;

    while( std::getline( std::cin, line ) ) {
      // YOUR WORK
      // Read tab-spearated "keyword\tfilename_count" lines from stdin
      // extract the keyword into new_keyword
      // if new_keyword is different from the previous keyword
	emit( );

      // extract file name and count

      // If hashmap doesn't contain this filename, put <filename, count>
      // as <key, value> into the hashmap
      // Otherwise, sum up a total and save as value into hashmap.
    }

    emit( ); 

    return 0;
}
